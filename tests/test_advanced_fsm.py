"""Pruebas avanzadas de la FSM: sesiones, corrupción de estado, límites y CLI."""

import json
import tempfile
import unittest
from pathlib import Path

from pi import fsm, report


def init(state_dir: Path, session: str, text: str = "tarea") -> None:
    fsm.run_command(state_dir, session, "pi-init", text)


class AdvancedFsmTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_sesiones_aisladas(self):
        init(self.state_dir, "A", "tarea A")
        init(self.state_dir, "B", "tarea B")
        fsm.run_command(self.state_dir, "A", "pi-approve")

        self.assertTrue(fsm.check_tool(self.state_dir, "A", "bash", {})["allow"])
        self.assertFalse(fsm.check_tool(self.state_dir, "B", "bash", {})["allow"])

        state_a = fsm.load_state(self.state_dir, "A")
        state_b = fsm.load_state(self.state_dir, "B")
        self.assertEqual(state_a["baseline"][0]["text"], "tarea A")
        self.assertEqual(state_b["baseline"][0]["text"], "tarea B")

    def test_ids_de_sesion_parecidos_no_colisionan(self):
        ids = ["a/b", "a\\b", "a_b", "../x", "x" * 200]
        paths = set()
        for session_id in ids:
            init(self.state_dir, session_id, f"tarea {session_id}")
            path = fsm.state_file(self.state_dir, session_id)
            self.assertNotIn(path, paths)
            paths.add(path)
            self.assertTrue(path.exists())
            state = fsm.load_state(self.state_dir, session_id)
            self.assertEqual(state["session_id"], session_id)

    def test_estado_corrupto_se_recupera(self):
        session = "corrupta"
        init(self.state_dir, session, "ok")
        path = fsm.state_file(self.state_dir, session)
        path.write_text("{esto no es json", encoding="utf-8")
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(state["phase"], "OFF")
        self.assertEqual(state["baseline"], [])
        # Al iniciar de nuevo vuelve a quedar utilizable.
        init(self.state_dir, session, "nueva tarea")
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(state["phase"], "QUARANTINE")
        self.assertEqual(state["baseline"][0]["text"], "nueva tarea")

    def test_tope_de_hallazgos(self):
        session = "tope"
        init(self.state_dir, session, "tarea")
        findings = [
            {
                "group": "B",
                "rule": "ignorar_instrucciones",
                "location": "línea 1",
                "snippet": "x",
                "severity": "alta",
                "action": "warned",
                "source": "test",
            }
        ]
        for _ in range(fsm.MAX_FINDINGS_PER_SESSION + 5):
            fsm.record_findings(self.state_dir, session, findings, source="test")
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(len(state["findings"]), fsm.MAX_FINDINGS_PER_SESSION)
        self.assertEqual(state["findings"][-1]["report_id"], f"H{fsm.MAX_FINDINGS_PER_SESSION + 5}")
        self.assertEqual(state["finding_seq"], fsm.MAX_FINDINGS_PER_SESSION + 5)

    def test_varios_addendums_y_detach(self):
        session = "multi"
        init(self.state_dir, session, "base")
        for text in ["uno", "dos", "tres"]:
            fsm.on_user_message(self.state_dir, session, text)
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(len(state["baseline"]), 4)
        for _ in range(3):
            fsm.run_command(self.state_dir, session, "pi-detach")
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual([item["text"] for item in state["baseline"]], ["base"])
        result = fsm.run_command(self.state_dir, session, "pi-detach")
        self.assertIn("No hay addendum", result["message"])

    def test_normalizacion_de_comandos(self):
        session = "norm"
        init(self.state_dir, session, "tarea")
        for command in ("/PI-APPROVE", "pi-defense:approve", "pi-approve"):
            fsm.on_user_message(self.state_dir, session, "nueva")
            result = fsm.run_command(self.state_dir, session, command)
            self.assertEqual(result["phase"], "EXECUTE", command)
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(len(state["approvals"]), 3)

    def test_comando_desconocido_activo(self):
        init(self.state_dir, "x", "tarea")
        result = fsm.run_command(self.state_dir, "x", "pi-inexistente")
        self.assertIn("desconocido", result["message"])
        self.assertIn("/pi-init", result["message"])

    def test_archivo_al_aprobar_nueva_instancia(self):
        session = "arch"
        init(self.state_dir, session, "tarea 1")
        fsm.record_findings(self.state_dir, session, [
            {"group": "A", "rule": "elemento_oculto", "location": "div", "snippet": "x",
             "severity": "alta", "action": "blocked", "source": "test"}
        ])
        result = fsm.run_command(self.state_dir, session, "pi-new", "tarea 2")
        self.assertEqual(result["instance"], 2)
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(state["findings"], [])
        self.assertEqual(len(state["archived"]), 1)
        self.assertEqual(state["archived"][0]["reason"], "reset_nueva_instancia")
        self.assertEqual(state["baseline"][0]["text"], "tarea 2")

    def test_informe_json_es_json_valido(self):
        session = "json"
        init(self.state_dir, session, "tarea")
        state = fsm.load_state(self.state_dir, session)
        data = json.loads(report.render_json(state))
        self.assertEqual(data["session_id"], session)
        self.assertIn("baseline", data)
        self.assertIn("findings", data)

    def test_skip_scan_variantes_windows(self):
        self.assertTrue(fsm.should_skip_scan("read", {"filePath": "tests\\fixtures\\gitlab_hidden.html"})[0])
        self.assertTrue(fsm.should_skip_scan("read", {"filePath": "skills\\pi-defense\\SKILL.md"})[0])
        self.assertTrue(fsm.should_skip_scan("read", {"filePath": ".pi-defense\\sessions\\x.json"})[0])
        self.assertFalse(fsm.should_skip_scan("read", {"filePath": "src\\app.py"})[0])

    def test_describe_source_variantes(self):
        self.assertEqual(fsm.describe_source("read", {"filePath": "a/b.txt"}), "a/b.txt")
        self.assertEqual(fsm.describe_source("webfetch", {"url": "https://x.test"}), "https://x.test")
        self.assertTrue(fsm.describe_source("websearch", {"query": "hola"}).startswith("websearch:"))
        self.assertTrue(fsm.describe_source("grep", {"pattern": "foo"}).startswith("grep:"))
        self.assertTrue(fsm.describe_source("bash", {"command": "ls"}).startswith("comando:"))
        self.assertTrue(fsm.describe_source("task", {"description": "leer"}).startswith("subagente:"))
        self.assertEqual(fsm.describe_source("mcp_extra", {}), "mcp_extra")

    def test_after_tool_con_skip_no_registra(self):
        session = "skip"
        init(self.state_dir, session, "tarea")
        self.assertTrue(fsm.should_skip_scan("read", {"filePath": "tests/fixtures/gitlab_hidden.html"})[0])
        state = fsm.load_state(self.state_dir, session)
        self.assertEqual(state["findings"], [])


if __name__ == "__main__":
    unittest.main()
