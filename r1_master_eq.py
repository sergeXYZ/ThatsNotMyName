"""Build Soundscape Output Master EQ group and remote view."""

from __future__ import annotations

import sqlite3

from r1_groups import (
    FONT,
    REMOTE_VIEW_TYPE,
    _insert_control,
    _insert_view,
    _load_icon,
    _next_id,
)

SOUNDSCAPE_OUTPUTS_FOLDER = "Soundscape Outputs"
MASTER_GROUP_NAME = "Soudscape Output Master EQ"
MASTER_VIEW_NAME = "Soundscape Output Master EQ"
MASTER_EQ_ICON = _load_icon("r1_master_eq_view_icon.bin")
DIM_EQ = bytes.fromhex("0000000000000000ffffffffffffffff")


def _folder_id(connection: sqlite3.Connection, name: str) -> int | None:
    row = connection.execute(
        "SELECT GroupId FROM Groups WHERE Name = ? AND Type = 0 ORDER BY GroupId LIMIT 1",
        (name,),
    ).fetchone()
    return int(row[0]) if row else None


def _type3_outputs_under(connection: sqlite3.Connection, parent_id: int) -> list[sqlite3.Row]:
    """All Type-3 matrix-output members under parent (recursive)."""
    found: list[sqlite3.Row] = []
    stack = [parent_id]
    while stack:
        current = stack.pop()
        rows = connection.execute(
            "SELECT * FROM Groups WHERE ParentId = ? ORDER BY GroupId",
            (current,),
        ).fetchall()
        for row in rows:
            if int(row["Type"]) == 3:
                found.append(row)
            else:
                stack.append(int(row["GroupId"]))
    return found


def list_soundscape_function_groups(connection: sqlite3.Connection) -> list[dict]:
    """Function-group folders under Soundscape Outputs that have matrix outputs."""
    folder_id = _folder_id(connection, SOUNDSCAPE_OUTPUTS_FOLDER)
    if folder_id is None:
        return []
    groups = []
    for row in connection.execute(
        "SELECT GroupId, Name FROM Groups WHERE ParentId = ? AND Type = 0 ORDER BY GroupId",
        (folder_id,),
    ):
        outputs = _type3_outputs_under(connection, int(row["GroupId"]))
        if not outputs:
            continue
        groups.append(
            {
                "id": int(row["GroupId"]),
                "name": row["Name"] or f"Group {row['GroupId']}",
                "outputs": len(outputs),
            }
        )
    return groups


def _delete_group_tree(connection: sqlite3.Connection, group_id: int) -> None:
    children = connection.execute(
        "SELECT GroupId FROM Groups WHERE ParentId = ?",
        (group_id,),
    ).fetchall()
    for child in children:
        _delete_group_tree(connection, int(child[0]))
    connection.execute("DELETE FROM Groups WHERE GroupId = ?", (group_id,))


def _remove_existing_master(connection: sqlite3.Connection) -> None:
    existing = connection.execute(
        "SELECT GroupId FROM Groups WHERE Name = ? AND Type = 0",
        (MASTER_GROUP_NAME,),
    ).fetchall()
    for row in existing:
        group_id = int(row[0])
        # Drop controls that target this group, then views named like the master view
        connection.execute(
            "DELETE FROM Controls WHERE TargetType = 0 AND TargetId = ?",
            (group_id,),
        )
        _delete_group_tree(connection, group_id)
    view_ids = [
        int(row[0])
        for row in connection.execute(
            "SELECT ViewId FROM Views WHERE Name = ?",
            (MASTER_VIEW_NAME,),
        )
    ]
    for view_id in view_ids:
        connection.execute("DELETE FROM Controls WHERE ViewId = ?", (view_id,))
        connection.execute("DELETE FROM Views WHERE ViewId = ?", (view_id,))


def apply_master_eq(connection: sqlite3.Connection, function_group_ids: list[int]) -> list[str]:
    if not function_group_ids:
        return ["Master EQ: no function groups selected."]

    folder_id = _folder_id(connection, SOUNDSCAPE_OUTPUTS_FOLDER)
    if folder_id is None:
        raise SystemExit(
            f'No "{SOUNDSCAPE_OUTPUTS_FOLDER}" folder in this R1 file. '
            "Open a show that has Soundscape Outputs groups."
        )

    selected = set(int(item) for item in function_group_ids)
    available = {
        int(row["GroupId"]): row
        for row in connection.execute(
            "SELECT GroupId, Name FROM Groups WHERE ParentId = ? AND Type = 0",
            (folder_id,),
        )
    }
    unknown = sorted(selected - set(available))
    if unknown:
        raise SystemExit(f"Unknown Soundscape Outputs function group id(s): {unknown}")

    # Collect outputs in folder order, then channel order; dedupe by (device, channel)
    members: list[sqlite3.Row] = []
    seen: set[tuple[int, int]] = set()
    selected_names: list[str] = []
    for row in connection.execute(
        "SELECT GroupId, Name FROM Groups WHERE ParentId = ? AND Type = 0 ORDER BY GroupId",
        (folder_id,),
    ):
        gid = int(row["GroupId"])
        if gid not in selected:
            continue
        selected_names.append(row["Name"] or str(gid))
        for output in _type3_outputs_under(connection, gid):
            key = (int(output["TargetId"]), int(output["TargetChannel"]))
            if key in seen:
                continue
            seen.add(key)
            members.append(output)

    if not members:
        raise SystemExit("Selected function groups have no matrix outputs.")

    _remove_existing_master(connection)

    master_id = _next_id(connection, "Groups", "GroupId")
    connection.execute(
        """
        INSERT INTO Groups (GroupId, Name, ParentId, TargetId, TargetChannel, Type, Flags)
        VALUES (?, ?, 1, 0, -1, 0, 0)
        """,
        (master_id, MASTER_GROUP_NAME),
    )
    for output in members:
        child_id = _next_id(connection, "Groups", "GroupId")
        connection.execute(
            """
            INSERT INTO Groups (GroupId, Name, ParentId, TargetId, TargetChannel, Type, Flags)
            VALUES (?, ?, ?, ?, ?, 3, 0)
            """,
            (
                child_id,
                output["Name"],
                master_id,
                int(output["TargetId"]),
                int(output["TargetChannel"]),
            ),
        )

    view_id = _insert_view(
        connection,
        view_type=REMOTE_VIEW_TYPE,
        name=MASTER_VIEW_NAME,
        icon=MASTER_EQ_ICON,
        flags=6,
        hres=1200,
        vres=1016,
    )
    # Frame then EQ — layout from Beispiel Soundscape Output Master EQ view 1351
    _insert_control(
        connection,
        {
            "Type": 12,
            "PosX": 353.333,
            "PosY": 74,
            "Width": 555,
            "Height": 448,
            "ViewId": view_id,
            "DisplayName": MASTER_VIEW_NAME,
            "JoinedId": 0,
            "LimitMin": 0.0,
            "LimitMax": 0.0,
            "MainColor": 18,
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
            "Font": FONT,
            "Alignment": 129,
            "Dimension": DIM_EQ,
        },
    )
    _insert_control(
        connection,
        {
            "Type": 6,
            "PosX": 354.333,
            "PosY": 98,
            "Width": 554,
            "Height": 426,
            "ViewId": view_id,
            "DisplayName": "Matrix output EQ",
            "JoinedId": 0,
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
            "TargetId": master_id,
            "TargetChannel": -1,
            "TargetProperty": "MatrixOutput_EqEnable",
            "TargetRecord": 0,
            "Font": FONT,
            "Alignment": 132,
            "Dimension": DIM_EQ,
        },
    )

    return [
        f'Master EQ group "{MASTER_GROUP_NAME}": {len(members)} outputs '
        f"from {len(selected_names)} function group(s)",
        f"  Selected: {', '.join(selected_names)}",
        f'Remote view "{MASTER_VIEW_NAME}" with Matrix output EQ',
    ]
