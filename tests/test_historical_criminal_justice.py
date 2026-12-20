from worldcore.historical_criminal_justice import (
    AllegationStatus, ActorParticipation, EventType, HistoricalJusticeCase,
    JusticeActor, JusticeEvent, JusticeRole,
)


def test_case_distinguishes_accused_from_convicted_and_records_execution():
    actor = JusticeActor(actor_id="P1", display_name="Example person")
    case = HistoricalJusticeCase(
        case_id="CASE-1",
        case_title="Example historical criminal case",
        actors=(
            ActorParticipation(
                participation_id="PART-1", actor_id=actor.actor_id,
                case_id="CASE-1", role=JusticeRole.ACCUSED,
                allegation_status=AllegationStatus.ACCUSED,
            ),
            ActorParticipation(
                participation_id="PART-2", actor_id=actor.actor_id,
                case_id="CASE-1", role=JusticeRole.EXECUTIONER,
            ),
        ),
        events=(
            JusticeEvent(
                event_id="EV-1", case_id="CASE-1",
                event_type=EventType.EXECUTION,
                description="Execution recorded in source",
            ),
        ),
    )
    assert case.validate() == []


def test_rejects_case_mismatched_event():
    case = HistoricalJusticeCase(
        case_id="CASE-2",
        case_title="Mismatch",
        events=(JusticeEvent(
            event_id="EV-2", case_id="OTHER",
            event_type=EventType.TRIAL,
        ),),
    )
    assert "event case_id mismatch" in case.validate()


def test_rejects_out_of_range_confidence():
    actor = JusticeActor(actor_id="P2", display_name="Person")
    case = HistoricalJusticeCase(
        case_id="CASE-3",
        case_title="Bad confidence",
        actors=(ActorParticipation(
            participation_id="PART-3", actor_id="P2",
            case_id="CASE-3", role=JusticeRole.WITNESS, confidence=1.2,
        ),),
    )
    assert "participation confidence must be between 0 and 1" in case.validate()
