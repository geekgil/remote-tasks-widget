"""Testes offline do AzureConnector.fetch() com mock de subprocess.run."""

from __future__ import annotations

import json
import subprocess

import pytest

from phonebox_tasks.config import AzureConfig
from phonebox_tasks.connectors.azure import AzureConnector
from phonebox_tasks.connectors.base import ConnectorAuthError, ConnectorError, MAX_ERROR_SUMMARY_LEN


def test_azure_fetch_ignores_stderr_warning_filters_types_and_encodes_project_url() -> None:
    captured_cmd: list[str] = []

    def fake_run(cmd, **kwargs):
        captured_cmd.extend(cmd)
        assert kwargs.get("shell") is False
        assert kwargs.get("timeout") == 20
        payload = [
            {
                "id": 101,
                "fields": {
                    "System.Id": 101,
                    "System.Title": "Fechada",
                    "System.State": "Closed",
                    "System.WorkItemType": "Task",
                    "System.TeamProject": "Meu Projeto",
                },
            },
            {
                "id": 102,
                "fields": {
                    "System.Id": 102,
                    "System.Title": "Container Macro",
                    "System.State": "Execution",
                    "System.WorkItemType": "Project",
                    "System.TeamProject": "Meu Projeto",
                },
            },
            {
                "id": 103,
                "fields": {
                    "System.Id": 103,
                    "System.Title": "Implementar widget",
                    "System.State": "Active",
                    "System.WorkItemType": "Task",
                    "System.TeamProject": "Meu Projeto",
                },
            },
        ]
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(payload),
            stderr="WARNING: Auto-detect was enabled but no Azure DevOps remote was found.",
        )

    cfg = AzureConfig(org_url="https://sua-org.visualstudio.com", projects=())
    tasks = AzureConnector(cfg, runner=fake_run).fetch()

    assert "--detect" in captured_cmd
    assert captured_cmd[captured_cmd.index("--detect") + 1] == "false"
    assert "--project" in captured_cmd
    assert captured_cmd[captured_cmd.index("--project") + 1] == ""

    assert len(tasks) == 1
    assert tasks[0].source == "azure"
    assert tasks[0].real_id == "103"
    assert tasks[0].source_scope == "Meu Projeto"
    assert tasks[0].url == "https://sua-org.visualstudio.com/Meu%20Projeto/_workitems/edit/103"


def test_azure_fetch_auth_expired_error() -> None:
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=1,
            stdout="",
            stderr="ERROR: AADSTS700082: The refresh token has expired due to inactivity. Bearer tok123",
        )

    cfg = AzureConfig(org_url="https://dev.azure.com/sua-org")
    with pytest.raises(ConnectorAuthError) as exc_info:
        AzureConnector(cfg, runner=fake_run).fetch()

    assert exc_info.value.code == "auth_expired"
    assert len(exc_info.value.summary) <= MAX_ERROR_SUMMARY_LEN
    assert "tok123" not in exc_info.value.summary


def test_azure_fetch_timeout_and_invalid_json() -> None:
    def fake_timeout(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=20)

    cfg = AzureConfig(org_url="https://dev.azure.com/sua-org")
    with pytest.raises(ConnectorError) as exc_t:
        AzureConnector(cfg, runner=fake_timeout).fetch()
    assert exc_t.value.code == "timeout"

    def fake_bad_json(cmd, **kwargs):
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="{not-json", stderr="")

    with pytest.raises(ConnectorError) as exc_j:
        AzureConnector(cfg, runner=fake_bad_json).fetch()
    assert exc_j.value.code == "invalid_payload"


def test_azure_tf401232_is_cli_error_not_auth_expired() -> None:
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=1,
            stdout="",
            stderr="ERROR: TF401232: Work item 999 does not exist.",
        )

    cfg = AzureConfig(org_url="https://sua-org.visualstudio.com")
    with pytest.raises(ConnectorError) as exc_info:
        AzureConnector(cfg, runner=fake_run).fetch()
    assert not isinstance(exc_info.value, ConnectorAuthError)
    assert exc_info.value.code == "cli_error"


def test_azure_url_fallback_preserves_dev_azure_org_and_projects_filter() -> None:
    captured_cmds: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        captured_cmds.append(cmd)
        payload = [
            {
                "id": 55,
                "url": "https://dev.azure.com/minha-org/guid-proj/_apis/wit/workItems/55",
                "fields": {
                    "System.Id": 55,
                    "System.Title": "Item Dev",
                    "System.State": "Active",
                    "System.WorkItemType": "Task",
                    "System.TeamProject": "Projeto A",
                },
            }
        ]
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout=json.dumps(payload), stderr="")

    cfg = AzureConfig(org_url="", projects=("Projeto A", "Projeto B"))
    tasks = AzureConnector(cfg, runner=fake_run).fetch()

    assert len(tasks) == 1
    assert tasks[0].url == "https://dev.azure.com/minha-org/Projeto%20A/_workitems/edit/55"
    assert captured_cmds[0][captured_cmds[0].index("--project") + 1] == ""
    wiql = captured_cmds[0][captured_cmds[0].index("--wiql") + 1]
    assert "[System.TeamProject] IN ('Projeto A', 'Projeto B')" in wiql


def test_azure_fetch_resolves_parent_titles_in_single_batch() -> None:
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == 1:
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=0,
                stdout=json.dumps(
                    [
                        {
                            "id": 201,
                            "fields": {
                                "System.Id": 201,
                                "System.Title": "Subtarefa 1",
                                "System.State": "Active",
                                "System.WorkItemType": "Task",
                                "System.TeamProject": "Meu Projeto",
                                "System.Parent": 100,
                            },
                        },
                        {
                            "id": 202,
                            "fields": {
                                "System.Id": 202,
                                "System.Title": "Subtarefa 2",
                                "System.State": "Active",
                                "System.WorkItemType": "Task",
                                "System.TeamProject": "Meu Projeto",
                                "System.Parent": 100,
                            },
                        },
                    ]
                ),
                stderr="",
            )
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(
                [{"id": 100, "fields": {"System.Id": 100, "System.Title": "Fase 2 - Desenvolvimento"}}]
            ),
            stderr="",
        )

    cfg = AzureConfig(org_url="https://sua-org.visualstudio.com", include_work_item_types=("Task",))
    tasks = AzureConnector(cfg, runner=fake_run).fetch()

    assert len(calls) == 2  # 1 query principal + 1 lote único para todos os pais
    assert len(tasks) == 2
    assert tasks[0].group == "Fase 2 - Desenvolvimento"
    assert tasks[0].list_title == "Fase 2 - Desenvolvimento"
    assert tasks[1].list_title == "Fase 2 - Desenvolvimento"
    assert tasks[0].project == "Meu Projeto"


def test_azure_resolves_grandparent_project_and_falls_back_to_team_project() -> None:
    calls: list[list[str]] = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        wiql = cmd[cmd.index("--wiql") + 1]
        if "[System.AssignedTo] = @me" in wiql:
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=0,
                stdout=json.dumps(
                    [
                        {
                            "id": 301,
                            "fields": {
                                "System.Id": 301,
                                "System.Title": "Implementar endpoint",
                                "System.State": "Active",
                                "System.WorkItemType": "Task",
                                "System.TeamProject": "Equipe Principal",
                                "System.Parent": 201,
                            },
                        },
                        {
                            "id": 302,
                            "fields": {
                                "System.Id": 302,
                                "System.Title": "Escrever testes",
                                "System.State": "Active",
                                "System.WorkItemType": "Task",
                                "System.TeamProject": "Equipe Principal",
                                "System.Parent": 202,
                            },
                        },
                        {
                            "id": 303,
                            "fields": {
                                "System.Id": 303,
                                "System.Title": "Ajuste avulso",
                                "System.State": "Active",
                                "System.WorkItemType": "Task",
                                "System.TeamProject": "Equipe Principal",
                                "System.Parent": 203,
                            },
                        },
                    ]
                ),
                stderr="",
            )
        if "201, 202, 203" in wiql:
            return subprocess.CompletedProcess(
                args=cmd,
                returncode=0,
                stdout=json.dumps(
                    [
                        {"id": 201, "fields": {"System.Id": 201, "System.Title": "Fase 2 - Dev", "System.Parent": 101}},
                        {"id": 202, "fields": {"System.Id": 202, "System.Title": "Fase 2 - Dev", "System.Parent": 102}},
                        {"id": 203, "fields": {"System.Id": 203, "System.Title": "Sem avô"}},
                    ]
                ),
                stderr="",
            )
        assert "101, 102" in wiql
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout=json.dumps(
                [
                    {"id": 101, "fields": {"System.Id": 101, "System.Title": "Projeto Alpha"}},
                    {"id": 102, "fields": {"System.Id": 102, "System.Title": "Projeto Beta"}},
                ]
            ),
            stderr="",
        )

    cfg = AzureConfig(org_url="https://sua-org.visualstudio.com", include_work_item_types=("Task",))
    tasks = AzureConnector(cfg, runner=fake_run).fetch()

    assert len(calls) == 3  # query principal + lote pais + lote avós
    assert [(t.real_id, t.list_title, t.project) for t in tasks] == [
        ("301", "Fase 2 - Dev", "Projeto Alpha"),
        ("302", "Fase 2 - Dev", "Projeto Beta"),
        ("303", "Sem avô", "Equipe Principal"),
    ]
