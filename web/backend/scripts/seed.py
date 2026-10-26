"""Create a demo user with one site and analyses of the seed-pool recordings.

    .\\.venv\\Scripts\\python.exe web\\backend\\scripts\\seed.py

Sign in as demo@example.org / reefdemo2026. Idempotent: if the demo user
exists the script reports it and stops. Analyses run inline (Fast model), so
no worker is needed. The seed pool is Williams et al. (2025) Sulawesi audio;
the site is named for where it was recorded, never for a health label.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import select  # noqa: E402

from app.auth.security import hash_password  # noqa: E402
from app.db.models import Analysis, Recording, Site, User  # noqa: E402
from app.db.session import get_sessionmaker  # noqa: E402
from app.routers.uploads import new_object_key  # noqa: E402
from app.storage.base import get_storage  # noqa: E402
from app.worker.tasks import run_analysis  # noqa: E402

REPO_ROOT = BACKEND.parents[1]
SEED_POOL = REPO_ROOT / "datasets" / "seed_pool"
EMAIL, PASSWORD = "demo@example.org", "reefdemo2026"


def recorded_at(name: str) -> datetime | None:
    """Williams filenames carry the date as YYMMDD in the 5th field."""
    try:
        return datetime.strptime(name.split(".")[4], "%y%m%d").replace(tzinfo=timezone.utc)
    except (IndexError, ValueError):
        return None


def main() -> None:
    db = get_sessionmaker()()
    if db.scalar(select(User).where(User.email == EMAIL)):
        print(f"{EMAIL} already exists — nothing to do.")
        return
    wavs = sorted(SEED_POOL.glob("*.wav"))
    if not wavs:
        sys.exit(f"No WAVs in {SEED_POOL}; the seed needs the seed pool.")

    user = User(email=EMAIL, password_hash=hash_password(PASSWORD), name="Demo researcher",
                organization="Marine AI demo", email_verified=True)
    db.add(user)
    db.flush()
    site = Site(owner_id=user.id, name="Badi, Spermonde (demo)", lat=-4.966, lon=119.283,
                description="Seed-pool recordings from Williams et al. (2025), Sulawesi.")
    db.add(site)
    db.commit()

    storage = get_storage()
    ids = []
    for wav in wavs:
        key = new_object_key(user.id, wav.name)
        storage.put_file(key, wav, "audio/wav")
        rec = Recording(owner_id=user.id, site_id=site.id, object_key=key, filename=wav.name,
                        recorded_at=recorded_at(wav.name), depth_m=None,
                        hydrophone="HydroMoth (Williams et al. 2025)")
        db.add(rec)
        db.flush()
        a = Analysis(owner_id=user.id, recording_id=rec.id, model="fast")
        db.add(a)
        db.commit()
        ids.append(a.id)
    db.close()

    for aid in ids:
        run_analysis(aid)
        print(f"  analysed {aid}")
    print(f"Seeded {EMAIL} / {PASSWORD}: 1 site, {len(ids)} analyses.")


if __name__ == "__main__":
    main()
