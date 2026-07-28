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

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import FastAPI, File, UploadFile
from pydantic import BaseModel

app = FastAPI(title="AdoptAI ML Mock")

_sessions: dict[str, dict[str, Any]] = {}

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
        "sex": "암컷",
        "is_neutered": False,
        "weight_kg": 8.5,
        "appearance": None,
        "health_conditions": [],
        "personality_notes": None,
        "rescue_region": None,
        "rescue_date": datetime.now(KOREA_TIMEZONE).date().isoformat(),
        "contact_methods": [],
    }


_QUESTION_BY_SLOT = {
    "rescue_region": "구조 지역을 알려주세요.",
    "contact_methods": "입양 문의 방법을 알려주세요.",
    "appearance": "아이의 모색이나 외형 특징을 알려주세요. 잘 모르시면 그렇게 말씀해 주세요.",
    "health_conditions": "건강 상태나 치료 중인 질환이 있을까요? 특이사항이 없으면 없다고 말씀해 주세요.",
    "personality_notes": "아이의 성격이나 입양 시 참고할 점을 알려주세요. 잘 모르시면 그렇게 말씀해 주세요.",
}


def _new_session() -> tuple[str, dict[str, Any]]:
    session_id = f"mock_{uuid.uuid4().hex[:12]}"
    session = {
        "slots": _fixed_slots(),
        "missing_slots": [
            "rescue_region",
            "contact_methods",
            "appearance",
            "health_conditions",
            "personality_notes",
        ],
        "corrected_text": "갈색 믹스견을 발견했어요.",
    }
    _sessions[session_id] = session
    return session_id, session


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


def _pipeline_response(session_id: str, session: dict[str, Any]) -> PipelineResponse:
    missing_slots = session["missing_slots"]
    pending_slot = missing_slots[0] if missing_slots else None
    return PipelineResponse(
        session_id=session_id,
        completed=not missing_slots,
        question=_QUESTION_BY_SLOT.get(pending_slot) if pending_slot else None,
        slots=session["slots"],
        corrected_text=session["corrected_text"],
        missing_slots=missing_slots,
        pending_slot=pending_slot,
        ready_for_notice=not missing_slots,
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
    session_id, session = _new_session()
    return _pipeline_response(session_id, session)


@app.post("/stt/transcribe-and-start", response_model=SttTranscribeAndStartResponse)
async def transcribe_and_start(
    file: UploadFile = File(...),
    use_prompt: bool = True,
) -> SttTranscribeAndStartResponse:
    await file.read()
    session_id, session = _new_session()
    base = _pipeline_response(session_id, session)
    return SttTranscribeAndStartResponse(
        stt_text="갈색 믹스견을 발견했어요.",
        use_prompt=use_prompt,
        **base.model_dump(),
    )


class PipelineAnswerRequest(BaseModel):
    session_id: str
    answer: str


def _is_unknown(answer: str) -> bool:
    normalized = answer.replace(" ", "")
    return any(value in normalized for value in ("모름", "모르겠", "미상", "알수없"))


def _apply_answer(session: dict[str, Any], answer: str) -> None:
    missing_slots: list[str] = session["missing_slots"]
    if not missing_slots:
        return

    slot = missing_slots.pop(0)
    value = answer.strip()
    slots = session["slots"]

    if slot == "rescue_region":
        slots[slot] = value or "서울 강남구"
    elif slot == "contact_methods":
        phone = re.search(r"(?:0\d{1,2}[- ]?)?\d{3,4}[- ]?\d{4}", value)
        slots[slot] = [{"type": "phone", "value": phone.group(0)}] if phone else [{"type": "other", "value": value}]
    elif slot == "health_conditions":
        if _is_unknown(value):
            slots[slot] = []
        elif any(term in value.replace(" ", "") for term in ("없음", "없어요", "건강함", "이상없")):
            slots[slot] = ["특이사항 없음"]
        else:
            slots[slot] = [value]
    else:
        slots[slot] = "미상" if _is_unknown(value) else value

    session["corrected_text"] = f"{session['corrected_text']} {value}".strip()


@app.post("/pipeline/answer", response_model=PipelineResponse)
async def pipeline_answer(body: PipelineAnswerRequest) -> PipelineResponse:
    session = _sessions.get(body.session_id)
    if session is None:
        # 개발용 mock에서도 실제 서비스와 같이 세션을 새로 시작하지 않는다.
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    _apply_answer(session, body.answer)
    return _pipeline_response(body.session_id, session)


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
    session = _sessions.get(body.session_id)
    slots = session["slots"] if session else _fixed_slots()
    return PipelineCompleteResponse(
        session_id=body.session_id,
        slots=slots,
        notice=NoticeResponse(
            title="[임시보호] 갈색 믹스견을 찾았어요",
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
                title="[임시보호] 갈색 믹스견의 가족을 찾아요",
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
