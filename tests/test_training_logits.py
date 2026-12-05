"""Run with the pinned training Python; base-only environments skip these checks."""

import importlib.util
import tempfile
import unittest
from pathlib import Path

from redline_align.config import load_yaml
from redline_align.training.runtime import check_environment, make_trainer
from redline_align.training.smoke import fixture_rows, tiny_model


@unittest.skipUnless(importlib.util.find_spec("trl"), "requires pinned training environment")
class CompletionLogitsTest(unittest.TestCase):
    def test_matches_full_logits_loss_reference_and_gradients(self):
        import torch
        from transformers import set_seed

        check_environment(cuda=False)
        set_seed(17)
        root = Path(__file__).resolve().parents[1]
        settings = {
            **load_yaml(root / "configs/training.yaml"),
            "max_sequence_length": 256,
            # Exercise the study's non-reentrant checkpointing path on CPU too.
            "gradient_checkpointing": True,
        }
        model, tokenizer = tiny_model()
        rows = fixture_rows(3)
        rows[0]["prompt"][0]["content"] = "Payment"
        rows[1]["prompt"][0]["content"] += " Payment within 30 days ." * 12
        rows[2]["chosen"][0]["content"] += " Payment is due ." * 3
        rows[2]["rejected"][0]["content"] = "Payment"
        with tempfile.TemporaryDirectory() as directory:
            trainer = make_trainer(
                model, tokenizer, rows, settings, Path(directory), 17, cuda=False, smoke=True
            )
            self.assertTrue(trainer.use_logits_to_keep)
            trainer.model.gradient_checkpointing_enable(
                gradient_checkpointing_kwargs={"use_reentrant": False}
            )
            trainer.model.enable_input_require_grads()
            # Move policy away from the reference: equal initial policies yield trivial loss.
            with torch.no_grad():
                for name, parameter in trainer.model.named_parameters():
                    if "lora_B" in name:
                        parameter.normal_(std=0.03)
            trainer.model.train()
            for indices in ([0], [1], [0, 1, 2]):
                with self.subTest(indices=indices):
                    batch = trainer.data_collator([trainer.train_dataset[i] for i in indices])

                    def evaluate(keep, batch):
                        trainer.use_logits_to_keep = keep
                        trainer.model.zero_grad(set_to_none=True)
                        calls = []

                        def capture(module, args, kwargs, output):
                            calls.append(
                                (
                                    args[0].detach().clone(),
                                    kwargs["attention_mask"].detach().clone(),
                                    output.logits.shape[1],
                                )
                            )

                        handle = trainer.model.register_forward_hook(capture, with_kwargs=True)
                        try:
                            with torch.no_grad():
                                policy = trainer.concatenated_forward(trainer.model, batch)
                                reference = trainer.compute_ref_log_probs(batch)
                            loss, metrics = trainer.get_batch_loss_metrics(trainer.model, batch)
                            loss.backward()
                        finally:
                            handle.remove()
                        gradients = {
                            name: parameter.grad.detach().clone()
                            for name, parameter in trainer.model.named_parameters()
                            if parameter.requires_grad and parameter.grad is not None
                        }
                        self.assertTrue(gradients)
                        self.assertTrue(any(value.abs().max() > 0 for value in gradients.values()))
                        self.assertGreater(
                            (policy["chosen_logps"] - reference[0]).abs().max().item(), 1e-6
                        )
                        return policy, reference, loss.detach(), metrics, gradients, calls

                    full = evaluate(False, batch)
                    kept = evaluate(True, batch)
                    for key in ("chosen_logps", "rejected_logps"):
                        torch.testing.assert_close(full[0][key], kept[0][key], rtol=1e-5, atol=1e-6)
                    for before, after in zip(full[1], kept[1], strict=True):
                        torch.testing.assert_close(before, after, rtol=1e-5, atol=1e-6)
                    torch.testing.assert_close(full[2], kept[2], rtol=1e-5, atol=1e-6)
                    self.assertEqual(full[3].keys(), kept[3].keys())
                    for key in full[3]:
                        self.assertAlmostEqual(full[3][key], kept[3][key], delta=1e-5, msg=key)
                    self.assertEqual(full[4].keys(), kept[4].keys())
                    for name in full[4]:
                        torch.testing.assert_close(
                            full[4][name], kept[4][name], rtol=1e-4, atol=1e-6
                        )
                    self.assertEqual(len(full[5]), 4)  # Policy and reference, twice each.
                    for before, after in zip(full[5], kept[5], strict=True):
                        # Both modes attend to identical full context, including padding.
                        torch.testing.assert_close(before[0], after[0], rtol=0, atol=0)
                        torch.testing.assert_close(before[1], after[1], rtol=0, atol=0)
                        self.assertEqual(before[2], before[0].shape[1])
                        self.assertLess(after[2], before[2])


if __name__ == "__main__":
    unittest.main()
