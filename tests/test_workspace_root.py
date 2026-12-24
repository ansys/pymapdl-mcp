# Copyright (C) 2025 - 2026 Synopsys, Inc. and ANSYS, Inc. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for the ``--workspace-root`` and ``--allowed-exec`` options."""

import asyncio
from unittest.mock import patch

from fastmcp import Client
import pytest

from ansys.mapdl.mcp import app, tools
from ansys.mapdl.mcp.server import PyMAPDLMCP, launcher


def _server(mock_mapdl, workspace_root=None, allowed_exec=None):
    server = PyMAPDLMCP(need_python=False)
    for tool in (tools.upload_file, tools.download_file, tools.launch_mapdl_session):
        server.add_tool(tool)
    server._cli_config = {"workspace_root": workspace_root, "allowed_exec": allowed_exec or []}
    mock_mapdl._exited = False
    mock_mapdl.upload.return_value = "model.db"
    mock_mapdl.download.return_value = ["file.rst"]
    return server


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.db").write_text("secret")
    (root / "model.db").write_text("model")
    return root, outside


@pytest.mark.unit
class TestWorkspaceRoot:
    async def test_paths_outside_root_are_rejected(self, mock_mapdl, workspace):
        root, outside = workspace
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            server.context.mapdl = mock_mapdl
            for path in (outside / "secret.db", root / ".." / "outside" / "secret.db"):
                result = await client.call_tool("upload_file", {"file_path": str(path)})
                assert "outside the workspace root" in result.content[0].text
            result = await client.call_tool(
                "download_file", {"file_name": "file.rst", "target_dir": str(outside)}
            )
            assert "outside the workspace root" in result.content[0].text
            server.context.mapdl = None
            with patch("ansys.mapdl.core.launch_mapdl") as launch:
                result = await client.call_tool(
                    "launch_mapdl_session", {"run_location": str(outside)}
                )
            assert "outside the workspace root" in result.content[0].text
            launch.assert_not_called()

        mock_mapdl.upload.assert_not_called()
        mock_mapdl.download.assert_not_called()

    async def test_symlink_escaping_root_is_rejected(self, mock_mapdl, workspace):
        root, outside = workspace
        link = root / "link"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("Symlinks not permitted on this system")
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            server.context.mapdl = mock_mapdl
            result = await client.call_tool("upload_file", {"file_path": str(link / "secret.db")})

        assert "outside the workspace root" in result.content[0].text
        mock_mapdl.upload.assert_not_called()

    async def test_paths_inside_root_are_allowed(self, mock_mapdl, workspace):
        root, _ = workspace
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            server.context.mapdl = mock_mapdl
            result = await client.call_tool("upload_file", {"file_path": str(root / "model.db")})
            assert "uploaded successfully" in result.content[0].text
            result = await client.call_tool(
                "download_file", {"file_name": "file.rst", "target_dir": str(root)}
            )
            assert "Successfully downloaded 1 file" in result.content[0].text
            server.context.mapdl = None
            with patch("ansys.mapdl.core.launch_mapdl", return_value=mock_mapdl) as launch:
                result = await client.call_tool("launch_mapdl_session", {"run_location": str(root)})
            assert "Successfully launched" in result.content[0].text
            assert launch.call_args.kwargs["run_location"] == str(root)

    async def test_exec_file_must_be_allowed_or_detected(self, mock_mapdl, workspace, tmp_path):
        root, _ = workspace
        allowed = tmp_path / "allowed" / "ansys261"
        detected = tmp_path / "v252" / "ansys" / "bin" / "ansys252"
        uploaded = root / "ansys261"
        server = _server(mock_mapdl, str(root), [str(allowed)])
        async with Client(server) as client:
            with (
                patch(
                    "ansys.tools.common.path.get_available_ansys_installations",
                    return_value={252: str(tmp_path / "v252")},
                ),
                patch("ansys.tools.common.path.find_mapdl", return_value=(str(detected), 25.2)),
                patch("ansys.mapdl.core.launch_mapdl", return_value=mock_mapdl) as launch,
            ):
                result = await client.call_tool(
                    "launch_mapdl_session", {"exec_file": str(uploaded)}
                )
                assert "not an allowed MAPDL executable" in result.content[0].text
                launch.assert_not_called()

                for exec_file in (allowed, detected):
                    server.context.mapdl = None
                    result = await client.call_tool(
                        "launch_mapdl_session", {"exec_file": str(exec_file)}
                    )
                    assert "Successfully launched" in result.content[0].text
                    assert launch.call_args.kwargs["exec_file"] == str(exec_file)

    async def test_download_file_name_cannot_leave_mapdl_dir(self, mock_mapdl, workspace):
        root, outside = workspace
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            server.context.mapdl = mock_mapdl
            for file_name in (
                str(outside / "secret*"),
                "C:/outside/secret*",
                "\\\\server\\share\\secret.db",
                "/etc/passwd",
                "../outside/secret*",
                "sub\\..\\..\\secret.db",
            ):
                result = await client.call_tool(
                    "download_file", {"file_name": file_name, "target_dir": str(root)}
                )
                assert "must be a name in the MAPDL working directory" in result.content[0].text

        mock_mapdl.download.assert_not_called()
        assert sorted(p.name for p in root.iterdir()) == ["model.db"]

    async def test_run_location_defaults_to_root(self, mock_mapdl, workspace):
        root, _ = workspace
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            with patch("ansys.mapdl.core.launch_mapdl", return_value=mock_mapdl) as launch:
                result = await client.call_tool("launch_mapdl_session", {})
        assert "Successfully launched" in result.content[0].text
        assert launch.call_args.kwargs["run_location"] == str(root)

    async def test_switches_changing_exec_or_dir_are_rejected(self, mock_mapdl, workspace):
        root, _ = workspace
        server = _server(mock_mapdl, str(root))
        async with Client(server) as client:
            with patch("ansys.mapdl.core.launch_mapdl", return_value=mock_mapdl) as launch:
                for switches in ("-custom /tmp/x", "-smp -DIR /tmp", "-Custom=/tmp/x", "-dir=/tmp"):
                    result = await client.call_tool(
                        "launch_mapdl_session", {"additional_switches": switches}
                    )
                    assert "not allowed with --workspace-root" in result.content[0].text
                launch.assert_not_called()
                result = await client.call_tool(
                    "launch_mapdl_session", {"additional_switches": "-smp -directory_x"}
                )
        assert "Successfully launched" in result.content[0].text
        assert launch.call_args.kwargs["additional_switches"] == "-smp -directory_x"

    async def test_unset_root_changes_nothing(self, mock_mapdl, workspace):
        _, outside = workspace
        server = _server(mock_mapdl)
        async with Client(server) as client:
            server.context.mapdl = mock_mapdl
            result = await client.call_tool(
                "upload_file", {"file_path": str(outside / "secret.db")}
            )
            assert "uploaded successfully" in result.content[0].text
            server.context.mapdl = None
            with patch("ansys.mapdl.core.launch_mapdl", return_value=mock_mapdl):
                result = await client.call_tool(
                    "launch_mapdl_session",
                    {"exec_file": str(outside / "x"), "run_location": str(outside)},
                )
            assert "Successfully launched" in result.content[0].text


@pytest.mark.unit
def test_cli_options_reach_config_and_warn(monkeypatch, tmp_path):
    monkeypatch.setattr(app, "_cli_config", getattr(app, "_cli_config", None), raising=False)
    with (
        patch.object(asyncio, "run", side_effect=lambda coroutine: coroutine.close()),
        patch.object(app, "disable"),
        patch("ansys.mapdl.mcp.server.logger") as logger,
    ):
        launcher(
            [
                "--workspace-root",
                str(tmp_path),
                "--allowed-exec",
                "/a/ansys",
                "--allowed-exec",
                "/b/ansys",
            ]
        )

    assert app._cli_config["workspace_root"] == str(tmp_path)
    assert app._cli_config["allowed_exec"] == ["/a/ansys", "/b/ansys"]
    warnings = " ".join(str(call.args[0]) for call in logger.warning.call_args_list)
    assert "not a sandbox" in warnings
    assert "/OUTPUT" in warnings


@pytest.mark.unit
def test_allowed_exec_without_root_warns(monkeypatch):
    monkeypatch.setattr(app, "_cli_config", getattr(app, "_cli_config", None), raising=False)
    with (
        patch.object(asyncio, "run", side_effect=lambda coroutine: coroutine.close()),
        patch.object(app, "disable"),
        patch("ansys.mapdl.mcp.server.logger") as logger,
    ):
        launcher(["--allowed-exec", "/a/ansys"])

    warnings = " ".join(str(call.args[0]) for call in logger.warning.call_args_list)
    assert "--allowed-exec is ignored without --workspace-root" in warnings
