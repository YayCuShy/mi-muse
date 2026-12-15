"""Tests del aprovechamiento de Deep Agents: subagentes y middleware."""

from itertools import cycle

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from mi_muse.agent import ALL_TOOLS, _middleware, _subagents, build_agent
from mi_muse.cli import _payload


class FakeToolModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_subagentes_especializados():
    fake = FakeToolModel(messages=cycle([AIMessage(content="Vale.")]))
    subagents = _subagents(ALL_TOOLS, fake, require_approval=True)
    names = [s["name"] for s in subagents]
    assert names == ["investigador", "organizador", "programador"]
    investigador = subagents[0]
    tool_names = {t.name for t in investigador["tools"]}
    assert "buscar_web" in tool_names
    assert "gmail_enviar" not in tool_names  # solo lectura
    organizador = subagents[1]
    assert "gmail_enviar" in organizador["interrupt_on"]


def test_middleware_y_payload():
    fake = FakeToolModel(messages=cycle([AIMessage(content="Vale.")]))
    middleware = _middleware(fake)
    assert len(middleware) >= 4
    assert _payload("@resumen-semanal hazlo")["pinned_skills"] == [
        "resumen-semanal"
    ]
    payload = _payload("/rubrica breve y con fuentes :: investiga X")
    assert payload["rubric"] == "breve y con fuentes"
    assert payload["messages"][0]["content"] == "investiga X"


def test_agente_completo_responde(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake = FakeToolModel(messages=cycle([AIMessage(content="Hola, Javier.")]))
    agent = build_agent(model=fake)
    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Hola"}]},
        {"configurable": {"thread_id": "test-deep"}},
    )
    assert result["messages"][-1].content == "Hola, Javier."
    assert (tmp_path / "workspace_agente" / "skills").exists()
