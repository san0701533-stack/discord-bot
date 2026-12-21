"""Keep test purchases out of accounting without changing Discord permissions."""

TEST_ROLE_IDS = frozenset({1569062644919566336, 1571087140886937672})


def has_test_role(member):
    return member is not None and any(role.id in TEST_ROLE_IDS for role in member.roles)


def test_buyers(guilds):
    return {member.id for guild in guilds for member in guild.members if has_test_role(member)}


def flag_existing(orders, ledger, buyer_ids):
    """Mark only identified purchases. Never clear a previous marker on role removal."""
    ids = {str(uid) for uid in buyer_ids}

    def mark(records):
        changed = False
        for row in records:
            if str(row.get("owner_id")) in ids and not row.get("test_order"):
                row["test_order"] = True
                changed = True
        return changed

    states = (entry.get("state") or {} for entry in orders.values())
    active = mark(s for s in states if s.get("status") not in (None, "draft", "cancelled"))
    return active, mark(ledger.values())


def keep_marker(saved, previous, guilds):
    # Rebuilding a Discord panel can recreate the state without its private metadata.
    if previous.get("test_order") and str(previous.get("owner_id")) == str(saved.get("owner_id")):
        saved["test_order"] = True
    elif saved.get("status") not in (None, "draft", "cancelled") and str(saved.get("owner_id")).isdigit():
        if any(has_test_role(g.get_member(int(saved["owner_id"]))) for g in guilds):
            saved["test_order"] = True
