"""Build R1 group trees, remote/positioning views, and position snapshots."""

from __future__ import annotations

import sqlite3
import struct
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from set_mtx_input_names import R1_PALETTE, nearest_palette

ROOT = Path(__file__).resolve().parent
TEMPLATES = ROOT / "templates"

CUSTOM_FOLDER_NAME = "Custom Groups by TNMN"
REMOTE_VIEW_TYPE = 1000
POSITIONING_VIEW_TYPE = 1001
DEFAULT_SPREAD = 0.5
POSITION_SCALE = 100.0
FONT = "Arial,12,-1,5,400,0,0,0,0,0,0,0,0,0,0,1"
DIM_MEMBER = bytes.fromhex("00000001000000010000000100000001")
DIM_GROUP = bytes.fromhex("0000000000000000ffffffffffffffff")
CPOSITION_NAME = b"dbaudio::CoreLib::DataTypes::CPosition\x00"


@dataclass
class MemberSpec:
    number: int
    name: str
    color_index: int
    pos_x: float | None = None
    pos_y: float | None = None


@dataclass
class GroupSpec:
    name: str
    color_index: int
    members: list[MemberSpec] = field(default_factory=list)

    def group_position(self) -> tuple[float, float] | None:
        positioned = [
            (m.number, m.pos_x, m.pos_y)
            for m in self.members
            if m.pos_x is not None and m.pos_y is not None
        ]
        if not positioned:
            return None
        _number, x, y = min(positioned, key=lambda item: item[0])
        return float(x) - 1.0, float(y) - 1.0


def pack_cposition(x: float, y: float, z: float = 0.0) -> bytes:
    body = struct.pack(">I", 1) + struct.pack(">ddd", float(x), float(y), float(z))
    return b"\x00\x01\x00\x00\x00\x00\x00\x00" + bytes([len(CPOSITION_NAME)]) + CPOSITION_NAME + body


def _load_icon(name: str) -> bytes:
    path = TEMPLATES / name
    if not path.is_file():
        # Minimal placeholder: big-endian count 1 + empty PNG signature is invalid;
        # use a 1x1 PNG wrapped like R1 icons (uint32BE=1 + PNG bytes).
        png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
        )
        return struct.pack(">I", 1) + png
    return path.read_bytes()


REMOTE_ICON = _load_icon("r1_remote_view_icon.bin")
POSITIONING_ICON = _load_icon("r1_positioning_view_icon.bin")


def _next_id(connection: sqlite3.Connection, table: str, column: str) -> int:
    row = connection.execute(f"SELECT MAX({column}) FROM {table}").fetchone()
    current = row[0] if row and row[0] is not None else 0
    return int(current) + 1


def _ensure_custom_folder(connection: sqlite3.Connection) -> int:
    row = connection.execute(
        "SELECT GroupId FROM Groups WHERE Name = ? AND Type = 0 LIMIT 1",
        (CUSTOM_FOLDER_NAME,),
    ).fetchone()
    if row:
        return int(row[0])
    group_id = _next_id(connection, "Groups", "GroupId")
    connection.execute(
        """
        INSERT INTO Groups (GroupId, Name, ParentId, TargetId, TargetChannel, Type, Flags)
        VALUES (?, ?, 1, 0, -1, 0, 0)
        """,
        (group_id, CUSTOM_FOLDER_NAME),
    )
    return group_id


def _insert_group_folder(connection: sqlite3.Connection, parent_id: int, name: str) -> int:
    group_id = _next_id(connection, "Groups", "GroupId")
    connection.execute(
        """
        INSERT INTO Groups (GroupId, Name, ParentId, TargetId, TargetChannel, Type, Flags)
        VALUES (?, ?, ?, 0, -1, 0, 0)
        """,
        (group_id, name, parent_id),
    )
    return group_id


def _insert_group_member(
    connection: sqlite3.Connection,
    parent_id: int,
    name: str,
    device_id: int,
    channel: int,
) -> int:
    group_id = _next_id(connection, "Groups", "GroupId")
    connection.execute(
        """
        INSERT INTO Groups (GroupId, Name, ParentId, TargetId, TargetChannel, Type, Flags)
        VALUES (?, ?, ?, ?, ?, 2, 0)
        """,
        (group_id, name, parent_id, device_id, channel),
    )
    return group_id


def _next_home_index(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT MAX(HomeViewIndex) FROM Views").fetchone()
    current = row[0] if row and row[0] is not None else -1
    return int(current) + 1


def _next_navi_index(connection: sqlite3.Connection) -> int:
    row = connection.execute("SELECT MAX(NaviBarIndex) FROM Views").fetchone()
    current = row[0] if row and row[0] is not None else -1
    return int(current) + 1


def _insert_view(
    connection: sqlite3.Connection,
    *,
    view_type: int,
    name: str,
    icon: bytes,
    flags: int,
    hres: int,
    vres: int,
    scaling_factor: float | None = None,
    scaling_pos_x: float | None = None,
    scaling_pos_y: float | None = None,
) -> int:
    view_id = _next_id(connection, "Views", "ViewId")
    home = _next_home_index(connection)
    navi = _next_navi_index(connection)
    connection.execute(
        """
        INSERT INTO Views (
            ViewId, Type, Name, Icon, Flags, HomeViewIndex, NaviBarIndex,
            HRes, VRes, ZoomLevel, ScalingFactor, ScalingPosX, ScalingPosY,
            ReferenceVenueObjectId
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 100, ?, ?, ?, ?)
        """,
        (
            view_id,
            view_type,
            name,
            icon,
            flags,
            home,
            navi,
            hres,
            vres,
            scaling_factor,
            scaling_pos_x,
            scaling_pos_y,
            0 if view_type == POSITIONING_VIEW_TYPE else None,
        ),
    )
    return view_id


def _insert_control(connection: sqlite3.Connection, fields: dict) -> int:
    control_id = _next_id(connection, "Controls", "ControlId")
    columns = [
        "ControlId",
        "Type",
        "PosX",
        "PosY",
        "Width",
        "Height",
        "ViewId",
        "DisplayName",
        "UniqueName",
        "JoinedId",
        "LimitMin",
        "LimitMax",
        "MainColor",
        "SubColor",
        "LabelColor",
        "LabelFont",
        "LabelAlignment",
        "LineThickness",
        "ThresholdValue",
        "Flags",
        "ActionType",
        "TargetType",
        "TargetId",
        "TargetChannel",
        "TargetProperty",
        "TargetRecord",
        "ConfirmOnMsg",
        "ConfirmOffMsg",
        "PictureIdDay",
        "PictureIdNight",
        "Font",
        "Alignment",
        "Dimension",
        "LogoId",
    ]
    values = {
        "ControlId": control_id,
        "UniqueName": None,
        "ConfirmOnMsg": None,
        "ConfirmOffMsg": None,
        "PictureIdDay": 0,
        "PictureIdNight": 0,
        "Font": FONT,
        "LogoId": 0,
        "Dimension": DIM_MEMBER,
        **fields,
    }
    connection.execute(
        f"INSERT INTO Controls ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
        [values.get(column) for column in columns],
    )
    return control_id


def _remote_controls(group_name: str, group_id: int, group_color: int) -> list[dict]:
    """Controls for one remote view, cloned from the Beispiel Gruppe template."""
    return [
        {
            "Type": 12,
            "PosX": 20,
            "PosY": 10,
            "Width": 1087,
            "Height": 560,
            "DisplayName": group_name,
            "JoinedId": 0,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": group_color,
            "SubColor": 1,
            "LabelColor": 16,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 70,
            "ActionType": 0,
            "TargetType": -1,
            "TargetId": 0,
            "TargetChannel": -1,
            "TargetProperty": None,
            "TargetRecord": 65535,
            "Alignment": 129,
        },
        {
            "Type": 12,
            "PosX": 40,
            "PosY": 50,
            "Width": 555,
            "Height": 448,
            "DisplayName": group_name,
            "JoinedId": 3,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": 0,
            "SubColor": 1,
            "LabelColor": 16,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 70,
            "ActionType": 0,
            "TargetType": -1,
            "TargetId": 0,
            "TargetChannel": -1,
            "TargetProperty": None,
            "TargetRecord": 65535,
            "Alignment": 129,
        },
        {
            "Type": 6,
            "PosX": 40,
            "PosY": 71,
            "Width": 554,
            "Height": 426,
            "DisplayName": f"{group_name} Matrix input EQ ",
            "JoinedId": 3,
            "LimitMin": 0.0,
            "LimitMax": 1.0,
            "MainColor": -1,
            "SubColor": -1,
            "LabelColor": 1,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 6,
            "ActionType": 1,
            "TargetType": 0,
            "TargetId": group_id,
            "TargetChannel": -1,
            "TargetProperty": "MatrixInput_EqEnable",
            "TargetRecord": 0,
            "Alignment": 132,
        },
        {
            "Type": 12,
            "PosX": 630,
            "PosY": 50,
            "Width": 140,
            "Height": 473,
            "DisplayName": "En-Space absolute",
            "JoinedId": 2,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": 13,
            "SubColor": 1,
            "LabelColor": 16,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 70,
            "ActionType": 0,
            "TargetType": -1,
            "TargetId": 0,
            "TargetChannel": -1,
            "TargetProperty": None,
            "TargetRecord": 65535,
            "Alignment": 129,
        },
        {
            "Type": 2,
            "PosX": 649,
            "PosY": 75,
            "Width": 100,
            "Height": 420,
            "DisplayName": "Absulute En-Space gain",
            "JoinedId": 2,
            "LimitMin": -120.0,
            "LimitMax": 24.0,
            "MainColor": 10,
            "SubColor": 5,
            "LabelColor": 1,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 6,
            "ActionType": 1,
            "TargetType": 0,
            "TargetId": group_id,
            "TargetChannel": -1,
            "TargetProperty": "MatrixInput_ReverbSendGain",
            "TargetRecord": 0,
            "Alignment": 132,
        },
        {
            "Type": 12,
            "PosX": 790,
            "PosY": 50,
            "Width": 140,
            "Height": 473,
            "DisplayName": "En-Space relative",
            "JoinedId": 1,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": 9,
            "SubColor": 1,
            "LabelColor": 16,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 70,
            "ActionType": 0,
            "TargetType": -1,
            "TargetId": 0,
            "TargetChannel": -1,
            "TargetProperty": None,
            "TargetRecord": 65535,
            "Alignment": 129,
        },
        {
            "Type": 2,
            "PosX": 809,
            "PosY": 75,
            "Width": 100,
            "Height": 420,
            "DisplayName": "Absulute En-Space gain",
            "JoinedId": 1,
            "LimitMin": -19.7,
            "LimitMax": 19.7,
            "MainColor": 10,
            "SubColor": 5,
            "LabelColor": 1,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 14,
            "ActionType": 1,
            "TargetType": 0,
            "TargetId": group_id,
            "TargetChannel": -1,
            "TargetProperty": "MatrixInput_ReverbSendGain",
            "TargetRecord": 0,
            "Alignment": 132,
        },
        {
            "Type": 12,
            "PosX": 950,
            "PosY": 50,
            "Width": 140,
            "Height": 80,
            "DisplayName": "Spread",
            "JoinedId": 4,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": 22,
            "SubColor": 1,
            "LabelColor": 16,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 70,
            "ActionType": 0,
            "TargetType": -1,
            "TargetId": 0,
            "TargetChannel": -1,
            "TargetProperty": None,
            "TargetRecord": 65535,
            "Alignment": 129,
        },
        {
            "Type": 3,
            "PosX": 968,
            "PosY": 85,
            "Width": 100,
            "Height": 24,
            "DisplayName": "Sound object spread",
            "JoinedId": 4,
            "LimitMin": 0.0,
            "LimitMax": 1.0,
            "MainColor": -1,
            "SubColor": -1,
            "LabelColor": 1,
            "LabelFont": 5,
            "LabelAlignment": 64,
            "LineThickness": 0,
            "ThresholdValue": 0.0,
            "Flags": 6,
            "ActionType": 1,
            "TargetType": 0,
            "TargetId": group_id,
            "TargetChannel": -1,
            "TargetProperty": "Positioning_Source_Spread",
            "TargetRecord": 0,
            "Alignment": 130,
        },
    ]


def _meter_or_fallback(member: MemberSpec, index: int) -> tuple[float, float]:
    if member.pos_x is not None and member.pos_y is not None:
        return float(member.pos_x), float(member.pos_y)
    return 0.0, float(index)


def _insert_snapshot(connection: sqlite3.Connection, name: str) -> int:
    snapshot_id = _next_id(connection, "Snapshots", "SnapshotId")
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    connection.execute(
        "INSERT INTO Snapshots (SnapshotId, Type, Name, Comment, CreatedOn) VALUES (?, 0, ?, NULL, ?)",
        (snapshot_id, name, created),
    )
    return snapshot_id


def _insert_snapshot_value(
    connection: sqlite3.Connection,
    *,
    snapshot_id: int,
    target_type: int,
    value,
    target_id: int,
    target_node: int,
    target_property: str | None,
    target_record: int,
) -> None:
    connection.execute(
        """
        INSERT INTO SnapshotValues (
            SnapshotId, SnapshotTargetType, Value, TargetId, TargetNode, TargetProperty, TargetRecord
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (snapshot_id, target_type, value, target_id, target_node, target_property, target_record),
    )


def apply_groups_views(
    connection: sqlite3.Connection,
    groups: list[GroupSpec],
    device_id: int,
) -> list[str]:
    """Create Custom Groups folder, per-group trees, remote/positioning views, snapshots."""
    if not groups:
        return ["Groups/views: no Group column values found."]

    folder_id = _ensure_custom_folder(connection)
    lines = [f"Custom folder: {CUSTOM_FOLDER_NAME}"]
    all_position_entries: list[tuple[int, int, bytes, float]] = []
    # (snapshot_target_type, target_id, position_blob, spread) for device members;
    # group SO uses type 1 / control id separately collected per group.
    group_snapshot_payloads: list[tuple[str, list[tuple], int, bytes]] = []

    for group in groups:
        if not group.members:
            continue
        group_id = _insert_group_folder(connection, folder_id, group.name)
        for member in group.members:
            _insert_group_member(connection, group_id, member.name, device_id, member.number)

        remote_id = _insert_view(
            connection,
            view_type=REMOTE_VIEW_TYPE,
            name=group.name,
            icon=REMOTE_ICON,
            flags=6,
            hres=1200,
            vres=1016,
        )
        for fields in _remote_controls(group.name, group_id, group.color_index):
            _insert_control(connection, {**fields, "ViewId": remote_id})

        xs: list[float] = []
        ys: list[float] = []
        member_payload: list[tuple] = []
        for index, member in enumerate(sorted(group.members, key=lambda item: item.number)):
            x, y = _meter_or_fallback(member, index)
            xs.append(x)
            ys.append(y)

        group_xy = group.group_position()
        if group_xy is None:
            group_xy = (min(xs) - 1.0, min(ys) - 1.0) if xs else (-1.0, -1.0)
        xs.append(group_xy[0])
        ys.append(group_xy[1])

        scaling_pos_x = min(xs) - 1.0
        scaling_pos_y = min(ys) - 1.0
        pos_view_id = _insert_view(
            connection,
            view_type=POSITIONING_VIEW_TYPE,
            name=group.name,
            icon=POSITIONING_ICON,
            flags=150,
            hres=1016,
            vres=1016,
            scaling_factor=POSITION_SCALE,
            scaling_pos_x=scaling_pos_x,
            scaling_pos_y=scaling_pos_y,
        )

        for index, member in enumerate(sorted(group.members, key=lambda item: item.number)):
            x, y = _meter_or_fallback(member, index)
            _insert_control(
                connection,
                {
                    "Type": 34,
                    "PosX": int(round(x * POSITION_SCALE)),
                    "PosY": int(round(y * POSITION_SCALE)),
                    "Width": 64,
                    "Height": 64,
                    "ViewId": pos_view_id,
                    "DisplayName": member.name,
                    "JoinedId": 0,
                    "LimitMin": 0.0,
                    "LimitMax": 0.0,
                    "MainColor": member.color_index,
                    "SubColor": 1,
                    "LabelColor": 1,
                    "LabelFont": 5,
                    "LabelAlignment": 64,
                    "LineThickness": 0,
                    "ThresholdValue": 0.0,
                    "Flags": 6,
                    "ActionType": 1,
                    "TargetType": 2,
                    "TargetId": device_id,
                    "TargetChannel": member.number,
                    "TargetProperty": "Positioning_Source_Position",
                    "TargetRecord": 0,
                    "Alignment": 132,
                    "Dimension": DIM_MEMBER,
                },
            )
            blob = pack_cposition(x, y)
            member_payload.append((0, device_id, member.number, blob, DEFAULT_SPREAD))
            all_position_entries.append((0, device_id, member.number, blob, DEFAULT_SPREAD))

        group_control_id = _insert_control(
            connection,
            {
                "Type": 34,
                "PosX": int(round(group_xy[0] * POSITION_SCALE)),
                "PosY": int(round(group_xy[1] * POSITION_SCALE)),
                "Width": 64,
                "Height": 64,
                "ViewId": pos_view_id,
                "DisplayName": group.name,
                "JoinedId": 0,
                "LimitMin": 0.0,
                "LimitMax": 0.0,
                "MainColor": group.color_index,
                "SubColor": 1,
                "LabelColor": 1,
                "LabelFont": 5,
                "LabelAlignment": 64,
                "LineThickness": 0,
                "ThresholdValue": 0.0,
                "Flags": 30,
                "ActionType": 1,
                "TargetType": 0,
                "TargetId": group_id,
                "TargetChannel": -1,
                "TargetProperty": "Positioning_Source_Position",
                "TargetRecord": 0,
                "Alignment": 132,
                "Dimension": DIM_GROUP,
            },
        )
        group_blob = pack_cposition(group_xy[0], group_xy[1])
        group_snapshot_payloads.append(
            (group.name, member_payload, group_control_id, group_blob)
        )
        all_position_entries.append((1, group_control_id, -1, group_blob, None))

        lines.append(
            f'  Group "{group.name}": {len(group.members)} members, '
            f"remote view, positioning view"
        )

    # Snapshots: All Initial Positions, then per-group Positions
    all_id = _insert_snapshot(connection, "All Initial Positions")
    for target_type, target_id, node, blob, spread in all_position_entries:
        if target_type == 0:
            _insert_snapshot_value(
                connection,
                snapshot_id=all_id,
                target_type=0,
                value=spread,
                target_id=target_id,
                target_node=node,
                target_property="Positioning_Source_Spread",
                target_record=0,
            )
    for target_type, target_id, node, blob, spread in all_position_entries:
        if target_type == 0:
            _insert_snapshot_value(
                connection,
                snapshot_id=all_id,
                target_type=0,
                value=blob,
                target_id=target_id,
                target_node=node,
                target_property="Positioning_Source_Position",
                target_record=0,
            )
        else:
            _insert_snapshot_value(
                connection,
                snapshot_id=all_id,
                target_type=1,
                value=blob,
                target_id=target_id,
                target_node=-1,
                target_property=None,
                target_record=65535,
            )

    for group_name, member_payload, group_control_id, group_blob in group_snapshot_payloads:
        snap_id = _insert_snapshot(connection, f"{group_name} Positions")
        for _tt, device, node, blob, spread in member_payload:
            _insert_snapshot_value(
                connection,
                snapshot_id=snap_id,
                target_type=0,
                value=spread,
                target_id=device,
                target_node=node,
                target_property="Positioning_Source_Spread",
                target_record=0,
            )
        for _tt, device, node, blob, spread in member_payload:
            _insert_snapshot_value(
                connection,
                snapshot_id=snap_id,
                target_type=0,
                value=blob,
                target_id=device,
                target_node=node,
                target_property="Positioning_Source_Position",
                target_record=0,
            )
        _insert_snapshot_value(
            connection,
            snapshot_id=snap_id,
            target_type=1,
            value=group_blob,
            target_id=group_control_id,
            target_node=-1,
            target_property=None,
            target_record=65535,
        )

    lines.append(
        f"Snapshots: All Initial Positions + {len(group_snapshot_payloads)} group position snapshot(s)"
    )
    return lines


def color_index_for(rgb: str | None, default: int = 21) -> int:
    if not rgb:
        return default
    index = nearest_palette(rgb, R1_PALETTE)
    return default if index is None else index
