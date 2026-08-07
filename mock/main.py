"""ML mock — stands in for STT and Vision during local BE/FE development.

Mirrors AdoptAI-STT's real contract (see AdoptAI-STT/api/routes/stt.py,
api/routes/pipeline.py, api/schemas.py: GET /health, POST /pipeline/start,
/stt/transcribe-and-start, POST /pipeline/answer, POST /pipeline/complete, and
POST /notice/generate-all) so
BE code written against this stub shouldn't need changes when pointed at the
real service. docker-compose.yml aliases this one container onto both the
`stt` and `vision` hostnames.

The photo endpoint also mirrors VISION's POST /select-best-photo contract.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, File, UploadFile
from pydantic import BaseModel

app = FastAPI(title="AdoptAI ML Mock")

_rounds: dict[str, int] = {}

# Shape mirrors AdoptAI-STT models/slots.py AdoptionNoticeSlots exactly — BE's
# draft_from_completion unpacks these keys into ApiDraftPetInfo, so key names
# (and the nested estimated_age/contact_methods shapes) must match the real
# service. Species is optional in STT but included here so dog/cat/other is
# preserved all the way into BE's draft schema.
KOREA_TIMEZONE = timezone(timedelta(hours=9), name="Asia/Seoul")


def _fixed_slots() -> dict[str, Any]:
    return {
        "name": "보리",
        "species": "dog",
        "breed": "믹스견",
        "estimated_age": {"value": 3, "unit": "년"},
        "sex": "미상",
        "is_neutered": False,
        "weight_kg": 8.5,
        "appearance": "갈색 단모",
        "health_conditions": [],
        "personality_notes": "사람을 잘 따름",
        "rescue_region": None,
        "rescue_date": datetime.now(KOREA_TIMEZONE).date().isoformat(),
        "contact_methods": [{"type": "phone", "value": "02-1234-5678"}],
    }


class PipelineResponse(BaseModel):
    session_id: str
    completed: bool
    question: str | None
    slots: dict[str, Any]
    corrected_text: str
    missing_slots: list[str]
    pending_slot: str | None = None
    ready_for_notice: bool
    ttl_remaining_seconds: int


def _pipeline_response(session_id: str, round_: int) -> PipelineResponse:
    if round_ == 0:
        return PipelineResponse(
            session_id=session_id,
            completed=False,
            question="구조(발견)하신 지역이 어디인가요?",
            slots=_fixed_slots(),
            corrected_text="갈색 믹스견을 발견했어요.",
            missing_slots=["rescue_region"],
            pending_slot="rescue_region",
            ready_for_notice=False,
            ttl_remaining_seconds=1800,
        )
    return PipelineResponse(
        session_id=session_id,
        completed=True,
        question=None,
        slots={**_fixed_slots(), "rescue_region": "서울 강남구"},
        corrected_text="갈색 믹스견을 서울 강남구에서 발견했어요.",
        missing_slots=[],
        pending_slot=None,
        ready_for_notice=True,
        ttl_remaining_seconds=1800,
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


class SttTranscribeAndStartResponse(PipelineResponse):
    stt_text: str
    use_prompt: bool


class PipelineStartRequest(BaseModel):
    stt_text: str


@app.post("/pipeline/start", response_model=PipelineResponse)
async def pipeline_start(body: PipelineStartRequest) -> PipelineResponse:
    session_id = f"mock_{uuid.uuid4().hex[:12]}"
    _rounds[session_id] = 0
    return _pipeline_response(session_id, 0)


@app.post("/stt/transcribe-and-start", response_model=SttTranscribeAndStartResponse)
async def transcribe_and_start(
    file: UploadFile = File(...),
    use_prompt: bool = True,
) -> SttTranscribeAndStartResponse:
    await file.read()
    session_id = f"mock_{uuid.uuid4().hex[:12]}"
    _rounds[session_id] = 0
    base = _pipeline_response(session_id, 0)
    return SttTranscribeAndStartResponse(
        stt_text="갈색 믹스견을 발견했어요.",
        use_prompt=use_prompt,
        **base.model_dump(),
    )


class PipelineAnswerRequest(BaseModel):
    session_id: str
    answer: str


@app.post("/pipeline/answer", response_model=PipelineResponse)
async def pipeline_answer(body: PipelineAnswerRequest) -> PipelineResponse:
    round_ = _rounds.get(body.session_id, 0) + 1
    _rounds[body.session_id] = round_
    return _pipeline_response(body.session_id, round_)


class PipelineCompleteRequest(BaseModel):
    session_id: str


class NoticeResponse(BaseModel):
    title: str
    body: str
    info_table: dict[str, str]
    platform: str
    faithfulness: dict[str, Any]


class PipelineCompleteResponse(BaseModel):
    session_id: str
    slots: dict[str, Any]
    notice: NoticeResponse


@app.post("/pipeline/complete", response_model=PipelineCompleteResponse)
async def pipeline_complete(body: PipelineCompleteRequest) -> PipelineCompleteResponse:
    slots = {**_fixed_slots(), "rescue_region": "서울 강남구"}
    return PipelineCompleteResponse(
        session_id=body.session_id,
        slots=slots,
        notice=NoticeResponse(
            title="[임시보호] 갈색 믹스견의 새 가족을 기다려요",
            body="서울 강남구에서 발견된 갈색 믹스견입니다. (mock 응답)",
            info_table={"품종": "믹스견", "발견 장소": "서울 강남구"},
            platform="naver_cafe",
            faithfulness={"passed": True, "flagged_sentences": []},
        ),
    )


class NoticeAllResponse(BaseModel):
    notices: dict[str, NoticeResponse]


@app.post("/notice/generate-all", response_model=NoticeAllResponse)
async def generate_all_notices(slots: dict[str, Any]) -> NoticeAllResponse:
    labels = {
        "instagram": "따뜻하고 간결한 인스타그램용",
        "daangn": "이웃에게 전하는 당근용",
        "naver_cafe": "상세한 네이버 카페용",
    }
    return NoticeAllResponse(
        notices={
            platform: NoticeResponse(
                title="[임시보호] 갈색 믹스견과 함께할 가족을 기다려요",
                body=f"서울 강남구에서 발견된 갈색 믹스견입니다. {label} 공고입니다. (mock 응답)",
                info_table={"품종": str(slots.get("breed") or "믹스견"), "발견 장소": str(slots.get("rescue_region") or "서울 강남구")},
                platform=platform,
                faithfulness={"passed": True, "flagged_sentences": []},
            )
            for platform, label in labels.items()
        }
    )


class ScoreItem(BaseModel):
    filename: str
    score: float
    student: float
    svr: float


class SelectBestPhotoResponse(BaseModel):
    best_index: int
    scores: list[ScoreItem]


@app.post("/select-best-photo", response_model=SelectBestPhotoResponse)
async def select_best_photo(images: list[UploadFile] = File(...)) -> SelectBestPhotoResponse:
    scores = [0.9 if index == 0 else 0.5 for index in range(len(images))]
    return SelectBestPhotoResponse(
        best_index=0,
        scores=[
            ScoreItem(filename=image.filename or "", score=score, student=score, svr=score)
            for image, score in zip(images, scores)
        ],
    )
