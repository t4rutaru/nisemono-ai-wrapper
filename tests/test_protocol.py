from nisemono import protocol
from nisemono.device import new_device_id
from nisemono.models import Answer, Question, State


def test_build_url():
    assert protocol.build_url("wss://example.test/ws", "dabc") == "wss://example.test/ws?dev=dabc&v=2"


def test_build_url_reconnect():
    url = protocol.build_url("wss://example.test/ws?x=1", "dabc", reconnect=True)
    assert url == "wss://example.test/ws?x=1&dev=dabc&v=2&re=1"


def test_encode_decode_roundtrip():
    msg = protocol.ask("こんにちは", "normal")
    assert protocol.decode(protocol.encode(msg)) == msg


def test_decode_ignores_pong_and_junk():
    assert protocol.decode('{"t":"pong"}') is None
    assert protocol.decode("ping") is None
    assert protocol.decode("[1,2,3]") is None


def test_message_builders():
    assert protocol.join(["normal", "photo"]) == {"t": "join", "modes": ["normal", "photo"]}
    assert protocol.leave() == {"t": "leave"}
    assert protocol.answer("q1", text="hi") == {"t": "answer", "qid": "q1", "text": "hi"}
    assert protocol.rate("q1", "down") == {"t": "rate", "qid": "q1", "v": "down"}


def test_device_id_shape():
    dev = new_device_id()
    assert dev.startswith("d")
    assert dev.isalnum()
    assert len(dev) > 10
    assert dev != new_device_id()


def test_state_from_msg():
    state = State.from_msg({"t": "state", "credits": 3, "mode": "normal", "tickets": [{"mode": "photo"}]})
    assert state.credits == 3
    assert state.revealed is False
    assert state.tickets == ({"mode": "photo"},)


def test_answer_from_msg():
    answer = Answer.from_msg({"t": "answer", "qid": "q1", "mode": "normal", "text": "42", "ms": 1200})
    assert answer.text == "42"
    assert answer.ms == 1200


def test_question_from_msg():
    question = Question.from_msg({"t": "prompt", "qid": "q1", "text": "why?", "mode": "normal", "reward": 1})
    assert question.qid == "q1"
    assert question.reward == 1
