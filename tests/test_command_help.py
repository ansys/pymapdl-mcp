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

"""Tests for the APDL command help resource (no MAPDL needed)."""

from urllib.parse import quote

from fastmcp import Client
import pytest

from ansys.mapdl.mcp import app, tools  # noqa: F401


async def _read(command: str) -> str:
    async with Client(app) as client:
        templates = await client.list_resource_templates()
        assert "help://commands/{command}" in {t.uriTemplate for t in templates}
        return (await client.read_resource(f"help://commands/{quote(command, safe='')}"))[0].text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("/PREP7", "Mechanical APDL Command: `/PREP7"),
        ("k", "Mechanical APDL Command: `K "),
        ("*GET", "Mechanical APDL Command: `\\*GET"),
        ("/SOLU", "Mechanical APDL Command: `/SOLU"),
        ("SOLU", "Mechanical APDL Command: `SOLU "),
    ],
)
async def test_known_command_returns_docstring(command, expected):
    """A known APDL command returns its PyMAPDL docstring, without a MAPDL session."""
    text = await _read(command)
    assert expected in text


@pytest.mark.asyncio
async def test_unknown_command_returns_clear_message():
    """An unknown command name returns a clear message instead of an error."""
    assert await _read("NOTACMD") == "Unknown APDL command: 'NOTACMD'."
