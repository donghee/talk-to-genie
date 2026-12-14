"""지니가 말하는 동안 "그만", "멈춰", "잠깐", "잠깐만"만 알아듣는다. 다른 말은 무시한다.

라이브 모델은 말하는 동안 사용자의 말을 듣지도, 글로 보내 주지도 않는다(2026-12-14 gemini-4-live 로 확인). 그래서 작은 한국어 인식기(sherpa-onnx)를
이 컴퓨터에서 돌린다. 말소리는 밖으로 나가지 않는다. 처음 한 번 모델(약 130MB, Apache-2.0)을 ~/.cache/talk-to-genie/stopword 에 받는다.
전화 음질(8kHz)은 알아듣지 못한다."""
import os, re, urllib.request
from pathlib import Path

REPO, REV = "k2-fsa/sherpa-onnx-streaming-zipformer-korean-2024-06-16", "84fd200583460a3adb7f68b8dd6a740359a775ff"
DIR = Path.home() / ".cache/talk-to-genie/stopword"
FILES = {"encoder-epoch-99-avg-1.int8.onnx": 126968852, "decoder-epoch-99-avg-1.int8.onnx": 2844692, "joiner-epoch-99-avg-1.int8.onnx": 2581421, "tokens.txt": 60246, "bpe.model": 314212}
WORDS = ("그만", "멈춰", "잠깐", "잠깐만")      # 더 잘 알아듣게 가중치를 주는 말
SCORE = 4      # 그 가중치. 2 면 "멈춰"를 놓칠 때가 있고, 6 이면 "엄청 많네"에도 멈춘다 (2026-12-14 합성 목소리 126개로 잼)
NOISE = 15 / 32768      # 들리지 않을 만큼의 잡음을 섞는다. 완전한 무음 뒤에 오는 "멈춰"를 "많지"로 듣기 때문이다 (브라우저가 조용할 때 무음을 보내기도 한다)
# 그 말만 했을 때만 맞는다: "멈추지 마", "그만큼", "그만두지 마"는 아니다
STOP = re.compile(r"(어|아|음|응|네|야|자|이제|지니야)*((이제)?(그만(해|해요|해줘|해줘요|해주세요|하세요|하자|말해|말해요|말해줘)?|멈춰(줘|져|요|줘요|주세요|봐)?|잠깐(만|만요)?))+")


def is_stop(text): return bool(STOP.fullmatch(re.sub(r"[\W_]+", "", text).lower()))


def fetch():
    DIR.mkdir(parents=True, exist_ok=True)
    for name, size in FILES.items():
        f = DIR / name
        if f.exists() and f.stat().st_size == size: continue
        tmp = f.with_suffix(".part")
        with urllib.request.urlopen(f"https://huggingface.co/{REPO}/resolve/{REV}/{name}", timeout=60) as r, open(tmp, "wb") as o:
            while b := r.read(1 << 20): o.write(b)
        if tmp.stat().st_size != size: raise OSError("받은 크기가 다르다: " + name)
        os.replace(tmp, f)
    if not (DIR / "bpe.vocab").exists():
        import sentencepiece
        m = sentencepiece.SentencePieceProcessor(model_file=str(DIR / "bpe.model"))
        (DIR / "bpe.vocab").write_text("".join(f"{m.id_to_piece(i)}\t{m.get_score(i)}\n" for i in range(m.get_piece_size())))
    (DIR / "words.txt").write_text("\n".join(WORDS) + "\n")


class StopWord:
    HOLD, END = 0.35, 0.8      # 멈추는 말 뒤로 이만큼 새 글이 없어야 맞다("그만" + "두지 마"), 이만큼 조용하면 새로 듣는다 (초)

    def __init__(self):
        import sherpa_onnx
        fetch(); f = lambda n: str(DIR / n)
        self.asr = sherpa_onnx.OnlineRecognizer.from_transducer(tokens=f("tokens.txt"), encoder=f("encoder-epoch-99-avg-1.int8.onnx"), decoder=f("decoder-epoch-99-avg-1.int8.onnx"),
            joiner=f("joiner-epoch-99-avg-1.int8.onnx"), num_threads=1, decoding_method="modified_beam_search", hotwords_file=f("words.txt"), hotwords_score=SCORE, modeling_unit="bpe", bpe_vocab=f("bpe.vocab"))
        import numpy as np
        self.noise = np.random.default_rng(0); self.reset()

    def reset(self):
        """새로 듣는다. 그때까지 들은 말을 돌려준다."""
        heard = getattr(self, "text", "")
        self.stream, self.text, self.still, self.fresh = self.asr.create_stream(), "", 0.0, True
        return heard

    def feed(self, pcm):
        """16kHz 모노 s16 조각. 방금 멈추라는 말이 끝났으면 True, 다른 말이 끝났으면 그 글, 아니면 False."""
        import numpy as np
        self.fresh = False; a = np.frombuffer(pcm, "<i2").astype("f4") / 32768
        a += self.noise.normal(0, NOISE, len(a)).astype("f4"); self.stream.accept_waveform(16000, a)
        while self.asr.is_ready(self.stream): self.asr.decode_stream(self.stream)
        text = self.asr.get_result(self.stream).strip()
        if text != self.text: self.text, self.still = text, 0.0; return False
        self.still += len(a) / 16000
        if text and self.still >= self.HOLD and is_stop(text): self.word = self.reset(); return True
        return self.reset() if text and self.still >= self.END else False
