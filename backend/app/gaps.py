def classify(last_id: int | None, new_id: int):
    if last_id is None:
        return "first", None, None
    if new_id <= last_id:
        return "dup", None, None
    if new_id == last_id + 1:
        return "ok", None, None
    return "gap", last_id + 1, new_id - 1
