def consult_external_reasoning(task: str) -> str:
    from elo_reasoning import consult
    from secret_store import read_secrets

    try:
        settings = read_secrets().get("reasoning", {})
    except RuntimeError:
        settings = {}
    return consult(task, settings)
