from pathlib import Path
import numpy as np
from tokenizers import Tokenizer
from huggingface_hub import snapshot_download
import onnxruntime as ort

MODEL = "intfloat/multilingual-e5-small"
DIM = 384


class Encoder:
    def __init__(self, folder, offline=False):
        folder.mkdir(parents=True, exist_ok=True)
        marker = folder / "revision"
        revision = marker.read_text().strip() if marker.exists() else None
        root = Path(snapshot_download(
            MODEL, revision=revision, cache_dir=str(folder),
            allow_patterns=["tokenizer.json", "onnx/model.onnx"],
            local_files_only=offline or bool(revision),
        ))
        self.tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self.tokenizer.no_padding()
        self.tokenizer.no_truncation()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(root / "onnx/model.onnx"), opts,
                                            providers=["CPUExecutionProvider"])
        self.version = MODEL + "@" + root.name
        if not revision:
            marker.write_text(root.name)

    def encode(self, texts):
        rows = [self.tokenizer.encode(t).ids for t in texts]
        width = max(map(len, rows))
        if width > 512:
            raise ValueError("입력이 512 토큰을 넘었습니다. 질문을 줄여 주세요.")
        ids = np.full((len(rows), width), self.tokenizer.token_to_id("<pad>"), dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, row in enumerate(rows):
            ids[i, :len(row)] = row
            mask[i, :len(row)] = 1
        inputs = dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids))
        output = self.session.run(None, {x.name: inputs[x.name] for x in self.session.get_inputs()})[0]
        pooled = (output * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        return (pooled / np.linalg.norm(pooled, axis=1, keepdims=True)).tolist()
