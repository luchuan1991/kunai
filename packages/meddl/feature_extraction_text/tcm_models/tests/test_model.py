import unittest

import torch
from transformers import BertForSequenceClassification, BertTokenizer


class TestTCMBertLoad(unittest.TestCase):
    def test_tokenizer_loads(self):
        path = "../../../../pretrain/nlp/bert-base-chinese"
        tokenizer = BertTokenizer.from_pretrained(path)
        out = tokenizer("舌红苔黄", return_tensors="pt")
        self.assertIn("input_ids", out)

    def test_model_forward(self):
        path = "../../../../pretrain/nlp/bert-base-chinese"
        model = BertForSequenceClassification.from_pretrained(path, num_labels=2)
        model.eval()
        tokenizer = BertTokenizer.from_pretrained(path)
        inputs = tokenizer("舌红苔黄", return_tensors="pt")
        with torch.no_grad():
            logits = model(**inputs).logits
        self.assertEqual(logits.shape[-1], 2)


if __name__ == "__main__":
    unittest.main()
