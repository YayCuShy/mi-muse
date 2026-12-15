"""Smoke test del grafo con un modelo falso, sin API key."""

from itertools import cycle

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from mi_muse.agent import build_agent


class FakeToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_agente_responde(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake = FakeToolModel(messages=cycle([AIMessage(content="Hola, Javier.")]))
    agent = build_agent(model=fake)

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Hola"}]},
        {"configurable": {"thread_id": "test"}},
    )

    assert result["messages"][-1].content == "Hola, Javier."
