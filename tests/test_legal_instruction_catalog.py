from worldcore.legal_instruction_catalog import describe_instruction


def test_documented_insert_instruction_is_classified_without_auto_apply():
    result = describe_instruction("VKLADA")
    assert result["known"] is True
    assert result["operation_class"] == "insert"
    assert result["automatic_application"] is False


def test_documented_replace_instruction_is_classified_without_auto_apply():
    result = describe_instruction("ZAMENUJE")
    assert result["known"] is True
    assert result["operation_class"] == "replace"
    assert result["automatic_application"] is False


def test_unknown_instruction_is_never_guessed():
    result = describe_instruction("UNVERIFIED_CODE")
    assert result["known"] is False
    assert result["operation_class"] == "unknown"
    assert result["automatic_application"] is False


def test_empty_instruction_is_unknown():
    assert describe_instruction(None)["known"] is False
