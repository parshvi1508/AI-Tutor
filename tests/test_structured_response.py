from src.tutor.responder import _parse_structured_response


def test_parse_full_structured():
    text = """## Answer
Photosynthesis is the process by which plants convert light energy into chemical energy [Page 42].

## Explanation
- Plants absorb sunlight through chlorophyll
- Water and CO2 are converted into glucose
- Oxygen is released as a byproduct

## Example
Think of a solar panel: just as it converts sunlight into electricity, plants convert sunlight into sugar.

## Follow-up
Can you explain why chlorophyll appears green?"""

    result = _parse_structured_response(text)
    assert "Photosynthesis" in result["answer"]
    assert len(result["explanation"]) == 3
    assert "solar panel" in result["example"]
    assert "chlorophyll" in result["follow_up"]


def test_parse_unstructured_fallback():
    text = "This is a plain answer without any section headers."
    result = _parse_structured_response(text)
    assert result["answer"] == text
    assert result["explanation"] == []
    assert result["example"] is None
    assert result["follow_up"] is None


def test_parse_partial_sections():
    text = """## Answer
The mitochondria is the powerhouse of the cell.

## Explanation
- It produces ATP through cellular respiration
- It has its own DNA"""

    result = _parse_structured_response(text)
    assert "mitochondria" in result["answer"]
    assert len(result["explanation"]) == 2
    assert result["example"] is None
    assert result["follow_up"] is None
