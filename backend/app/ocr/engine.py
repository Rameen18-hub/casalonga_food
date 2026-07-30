"""
OCR engine abstraction.

Default engine is Tesseract (via pytesseract) — lightweight, no GPU needed,
good accuracy on clean printed invoices once preprocessed, and easy to run
in a small Docker container. PaddleOCR and Donut are wired in as swappable
alternatives (set OCR_ENGINE=paddleocr or OCR_ENGINE=donut) for teams that
want higher accuracy on messier layouts and are willing to carry the extra
model weight — neither is installed by default to keep the base image small.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.config import settings


@dataclass
class OCRResult:
    text: str
    avg_confidence: float
    structured_data: dict | None = None  # only Donut fills this


class BaseOCREngine:
    def run(self, image: np.ndarray) -> OCRResult:
        raise NotImplementedError


class TesseractEngine(BaseOCREngine):
    def __init__(self, langs: str = "eng+ita"):
        self.langs = langs

    def run(self, image: np.ndarray) -> OCRResult:
        import pytesseract

        config = "--oem 3 --psm 6"
        data = pytesseract.image_to_data(
            image, lang=self.langs, config=config,
            output_type=pytesseract.Output.DICT,
        )

        words = []
        confidences = []
        for i, word in enumerate(data["text"]):
            if word.strip():
                words.append(word)
                conf = data["conf"][i]
                try:
                    conf = float(conf)
                    if conf >= 0:
                        confidences.append(conf)
                except (ValueError, TypeError):
                    pass

        text = pytesseract.image_to_string(image, lang=self.langs, config=config)
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(text=text, avg_confidence=round(avg_conf, 2))


class PaddleOCREngine(BaseOCREngine):
    """
    Optional higher-accuracy engine. Not installed by default (heavy
    dependency) — install `paddlepaddle` + `paddleocr` and set
    OCR_ENGINE=paddleocr to activate.
    """
    _reader = None

    def __init__(self, langs: str = "en"):
        self.langs = langs

    def _get_reader(self):
        if PaddleOCREngine._reader is None:
            from paddleocr import PaddleOCR
            PaddleOCREngine._reader = PaddleOCR(use_angle_cls=True, lang=self.langs, show_log=False)
        return PaddleOCREngine._reader

    def run(self, image: np.ndarray) -> OCRResult:
        reader = self._get_reader()
        result = reader.ocr(image, cls=True)

        lines = []
        confidences = []
        for block in result:
            for _box, (text, conf) in block:
                lines.append(text)
                confidences.append(conf * 100)

        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return OCRResult(text="\n".join(lines), avg_confidence=round(avg_conf, 2))


class DonutEngine(BaseOCREngine):
    """
    Invoice-specialized vision-to-text model. No separate OCR step needed —
    the model reads the image directly and outputs structured JSON
    (vendor, date, amount, line items) instead of raw text. Not installed
    by default (torch + transformers, ~2-3GB) — install and set
    OCR_ENGINE=donut to activate.
    """
    _model = None
    _processor = None

    def __init__(self, model_name: str = "mychen76/invoice-and-receipts_donut_v1"):
        self.model_name = model_name

    def _load(self):
        if DonutEngine._model is None:
            from transformers import DonutProcessor, VisionEncoderDecoderModel
            DonutEngine._processor = DonutProcessor.from_pretrained(self.model_name)
            DonutEngine._model = VisionEncoderDecoderModel.from_pretrained(self.model_name)
        return DonutEngine._model, DonutEngine._processor

    def run(self, image) -> OCRResult:
        from PIL import Image
        import cv2

        model, processor = self._load()

        if len(image.shape) == 2:
            image = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
        pil_image = Image.fromarray(image).convert("RGB")

        pixel_values = processor(pil_image, return_tensors="pt").pixel_values
        task_prompt = "<s_cord-v2>"
        decoder_input_ids = processor.tokenizer(
            task_prompt, add_special_tokens=False, return_tensors="pt"
        ).input_ids

        outputs = model.generate(
            pixel_values,
            decoder_input_ids=decoder_input_ids,
            max_length=model.decoder.config.max_position_embeddings,
            pad_token_id=processor.tokenizer.pad_token_id,
            eos_token_id=processor.tokenizer.eos_token_id,
            use_cache=True,
            bad_words_ids=[[processor.tokenizer.unk_token_id]],
            return_dict_in_generate=True,
        )

        sequence = processor.batch_decode(outputs.sequences)[0]
        donut_json = processor.token2json(sequence)
        sequence = sequence.replace(processor.tokenizer.eos_token, "").replace(
            processor.tokenizer.pad_token, ""
        )
        return OCRResult(text=sequence, avg_confidence=0.0, structured_data=donut_json)


def get_ocr_engine() -> BaseOCREngine:
    if settings.OCR_ENGINE == "paddleocr":
        return PaddleOCREngine()
    if settings.OCR_ENGINE == "donut":
        return DonutEngine()
    return TesseractEngine(langs=settings.TESSERACT_LANGS)
