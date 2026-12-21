#!/opt/homebrew/bin/python3
"""Build 3 E-Ink optimized AnkiDroid (.apkg) decks: Daily English, Travel Japanese, Kids English."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anki_data.deck_daily_en import DAILY_ENGLISH_100
from anki_data.deck_travel_jp import TRAVEL_JAPANESE_100
from anki_data.deck_kids_en import KIDS_ENGLISH_100
from anki_data.deck_kids_g2 import KIDS_G2_ENGLISH_100

BASE_CSS = """
.card {
  font-family: "Noto Sans TC", "PingFang TC", sans-serif;
  background-color: #ffffff;
  color: #18202a;
  text-align: center;
  padding: 24px 18px;
  line-height: 1.55;
}
.tag {
  display: inline-block;
  font-size: 14px;
  font-weight: bold;
  padding: 3px 12px;
  border-radius: 12px;
  border: 1.5px solid #18202a;
  margin-bottom: 14px;
}
.tag-en { color: #206694; border-color: #206694; }
.tag-jp { color: #d63428; border-color: #d63428; }
.tag-kid { color: #1c7c70; border-color: #1c7c70; }
.main {
  font-size: 34px;
  font-weight: 700;
  color: #18202a;
  margin: 10px 0 8px 0;
}
.main-kid {
  font-size: 46px;
  font-weight: 800;
  color: #18202a;
  margin: 8px 0;
}
.icon-kid {
  font-size: 68px;
  margin-bottom: 6px;
}
.sub {
  font-size: 20px;
  color: #4f5d6b;
  margin-bottom: 10px;
}
.divider {
  border: none;
  border-top: 2px solid #d4d0c8;
  margin: 18px auto;
  width: 85%;
}
.meaning {
  font-size: 28px;
  font-weight: 700;
  color: #d63428;
  margin: 8px 0 14px 0;
}
.example-box {
  text-align: left;
  border: 1.5px solid #206694;
  border-radius: 10px;
  padding: 12px 16px;
  margin: 12px auto 0 auto;
  max-width: 560px;
  background: #f9fbfc;
}
.ex-primary {
  font-size: 20px;
  font-weight: 600;
  color: #18202a;
  margin-bottom: 4px;
}
.ex-zh {
  font-size: 18px;
  color: #4f5d6b;
}
.tip {
  font-size: 16px;
  color: #1c7c70;
  margin-top: 10px;
}
""".strip()


def _guid(seed: str) -> str:
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]


def _checksum(first_field: str) -> int:
    return int(hashlib.sha1(first_field.encode("utf-8")).hexdigest()[:8], 16)


def write_apkg(
    out_path: Path,
    deck_id: int,
    model_id: int,
    deck_name: str,
    model_name: str,
    fields: list[str],
    qfmt: str,
    afmt: str,
    rows: list[tuple[str, ...]],
) -> None:
    now_s = int(time.time())
    now_ms = now_s * 1000

    flds_spec = [
        {
            "name": name,
            "ord": idx,
            "sticky": False,
            "rtl": False,
            "font": "Arial",
            "size": 20,
            "media": [],
        }
        for idx, name in enumerate(fields)
    ]

    models = {
        str(model_id): {
            "id": model_id,
            "name": model_name,
            "type": 0,
            "mod": now_s,
            "usn": -1,
            "sortf": 0,
            "did": deck_id,
            "tmpls": [
                {
                    "name": "Card 1",
                    "ord": 0,
                    "qfmt": qfmt,
                    "afmt": afmt,
                    "bqfmt": "",
                    "bafmt": "",
                    "did": None,
                    "bfont": "",
                    "bsize": 0,
                }
            ],
            "flds": flds_spec,
            "css": BASE_CSS,
            "latexPre": "",
            "latexPost": "",
            "latexsvg": False,
            "req": [[0, "all", [0]]],
            "tags": [],
            "vers": [],
        }
    }

    decks = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": now_s,
            "usn": -1,
            "lrnToday": [0, 0],
            "revToday": [0, 0],
            "newToday": [0, 0],
            "timeToday": [0, 0],
            "collapsed": False,
            "browserCollapsed": False,
            "desc": "",
            "dyn": 0,
            "conf": 1,
            "extendNew": 0,
            "extendRev": 0,
        },
        str(deck_id): {
            "id": deck_id,
            "name": deck_name,
            "mod": now_s,
            "usn": -1,
            "lrnToday": [0, 0],
            "revToday": [0, 0],
            "newToday": [0, 0],
            "timeToday": [0, 0],
            "collapsed": False,
            "browserCollapsed": False,
            "desc": "為 momoBOOK 7 吋彩色電子紙設計的清晰卡片牌組",
            "dyn": 0,
            "conf": 1,
            "extendNew": 0,
            "extendRev": 0,
        },
    }

    dconf = {
        "1": {
            "id": 1,
            "name": "Default",
            "mod": 0,
            "usn": 0,
            "maxTaken": 60,
            "autoplay": True,
            "timer": 0,
            "replayq": True,
            "new": {
                "bury": False,
                "delays": [1, 10],
                "initialFactor": 2500,
                "ints": [1, 4, 7],
                "order": 1,
                "perDay": 20,
            },
            "rev": {
                "bury": False,
                "ease4": 1.3,
                "fuzz": 0.05,
                "ivlFct": 1,
                "maxIvl": 36500,
                "perDay": 200,
            },
            "lapse": {
                "delays": [10],
                "leechAction": 0,
                "leechFails": 8,
                "minInt": 1,
                "mult": 0,
            },
        }
    }

    conf = {
        "activeDecks": [deck_id],
        "curDeck": deck_id,
        "newSpread": 0,
        "collapseTime": 1200,
        "timeLim": 0,
        "estTimes": True,
        "dueCounts": True,
        "curModel": str(model_id),
        "nextPos": len(rows) + 1,
        "sortType": "noteFld",
        "sortBackwards": False,
        "addToCur": True,
    }

    with tempfile.TemporaryDirectory() as td:
        db_path = Path(td) / "collection.anki2"
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.executescript(
            """
            CREATE TABLE col (
                id integer primary key,
                crt integer not null,
                mod integer not null,
                scm integer not null,
                ver integer not null,
                dty integer not null,
                usn integer not null,
                ls integer not null,
                conf text not null,
                models text not null,
                decks text not null,
                dconf text not null,
                tags text not null
            );
            CREATE TABLE notes (
                id integer primary key,
                guid text not null,
                mid integer not null,
                mod integer not null,
                usn integer not null,
                tags text not null,
                flds text not null,
                sfld integer not null,
                csum integer not null,
                flags integer not null,
                data text not null
            );
            CREATE TABLE cards (
                id integer primary key,
                nid integer not null,
                did integer not null,
                ord integer not null,
                mod integer not null,
                usn integer not null,
                type integer not null,
                queue integer not null,
                due integer not null,
                ivl integer not null,
                factor integer not null,
                reps integer not null,
                lapses integer not null,
                left integer not null,
                odue integer not null,
                odid integer not null,
                flags integer not null,
                data text not null
            );
            CREATE TABLE revlog (
                id integer primary key,
                cid integer not null,
                usn integer not null,
                ease integer not null,
                ivl integer not null,
                lastIvl integer not null,
                factor integer not null,
                time integer not null,
                type integer not null
            );
            CREATE TABLE graves (
                usn integer not null,
                oid integer not null,
                type integer not null
            );
            CREATE INDEX ix_notes_usn on notes (usn);
            CREATE INDEX ix_cards_usn on cards (usn);
            CREATE INDEX ix_revlog_usn on revlog (usn);
            CREATE INDEX ix_cards_nid on cards (nid);
            CREATE INDEX ix_cards_sched on cards (did, queue, due);
            CREATE INDEX ix_revlog_cid on revlog (cid);
            CREATE INDEX ix_notes_csum on notes (csum);
            """
        )
        cur.execute(
            "INSERT INTO col VALUES (1, ?, ?, ?, 11, 0, -1, 0, ?, ?, ?, ?, '{}')",
            (
                now_s,
                now_ms,
                now_ms,
                json.dumps(conf, ensure_ascii=False),
                json.dumps(models, ensure_ascii=False),
                json.dumps(decks, ensure_ascii=False),
                json.dumps(dconf, ensure_ascii=False),
            ),
        )
        for i, row in enumerate(rows, start=1):
            nid = now_ms + deck_id % 10000 + i * 10
            cid = nid + 1
            flds = "\x1f".join(row)
            sfld = row[0]
            cur.execute(
                "INSERT INTO notes VALUES (?, ?, ?, ?, -1, '', ?, ?, ?, 0, '')",
                (nid, _guid(f"{deck_id}:{sfld}"), model_id, now_s, flds, sfld, _checksum(sfld)),
            )
            cur.execute(
                "INSERT INTO cards VALUES (?, ?, ?, 0, ?, -1, 0, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, '')",
                (cid, nid, deck_id, now_s, i),
            )
        conn.commit()
        conn.close()

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(db_path, "collection.anki2")
            zf.writestr("media", "{}")
    print(f"Created {out_path} ({len(rows)} cards)")


def main() -> None:
    out_dir = Path(__file__).resolve().parents[2] / "Anki牌組"

    write_apkg(
        out_path=out_dir / "01_日常英文_生活會話.apkg",
        deck_id=1767000101,
        model_id=1767000201,
        deck_name="日常英文｜生活實用會話",
        model_name="momoBOOK Daily English",
        fields=["Phrase", "Category", "IPA", "Meaning", "Example", "ExampleZh"],
        qfmt=(
            '<div class="tag tag-en">{{Category}}</div>'
            '<div class="main">{{Phrase}}</div>'
            '<div class="sub">{{IPA}}</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr class="divider">'
            '<div class="meaning">{{Meaning}}</div>'
            '<div class="example-box">'
            '<div class="ex-primary">{{Example}}</div>'
            '<div class="ex-zh">{{ExampleZh}}</div>'
            '</div>'
        ),
        rows=[(p, c, ipa, m, ex, ez) for (c, p, ipa, m, ex, ez) in DAILY_ENGLISH_100],
    )

    write_apkg(
        out_path=out_dir / "02_旅遊日文_日本自由行.apkg",
        deck_id=1767000102,
        model_id=1767000202,
        deck_name="旅遊日文｜日本自由行必備",
        model_name="momoBOOK Travel Japanese",
        fields=["Japanese", "Category", "Romaji", "Meaning", "Tip"],
        qfmt=(
            '<div class="tag tag-jp">{{Category}}</div>'
            '<div class="main">{{Japanese}}</div>'
            '<div class="sub">{{Romaji}}</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr class="divider">'
            '<div class="meaning">{{Meaning}}</div>'
            '<div class="tip">💡 {{Tip}}</div>'
        ),
        rows=[(jp, c, r, m, tip) for (c, jp, r, m, tip) in TRAVEL_JAPANESE_100],
    )

    write_apkg(
        out_path=out_dir / "03_兒童英文_彩色圖文單字.apkg",
        deck_id=1767000103,
        model_id=1767000203,
        deck_name="兒童英文｜彩色圖文單字",
        model_name="momoBOOK Kids English",
        fields=["Word", "Category", "Icon", "Phonics", "Meaning", "Sentence", "SentenceZh"],
        qfmt=(
            '<div class="tag tag-kid">{{Category}}</div>'
            '<div class="icon-kid">{{Icon}}</div>'
            '<div class="main-kid">{{Word}}</div>'
            '<div class="sub">{{Phonics}}</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr class="divider">'
            '<div class="meaning">{{Meaning}}</div>'
            '<div class="example-box">'
            '<div class="ex-primary">{{Sentence}}</div>'
            '<div class="ex-zh">{{SentenceZh}}</div>'
            '</div>'
        ),
        rows=[(w, c, ic, ph, m, s, sz) for (c, ic, w, ph, m, s, sz) in KIDS_ENGLISH_100],
    )


    write_apkg(
        out_path=out_dir / "04_兒童英文_小二進階100詞.apkg",
        deck_id=1767000104,
        model_id=1767000204,
        deck_name="兒童英文｜小二進階單字與會話",
        model_name="momoBOOK Kids G2 English",
        fields=["Word", "Category", "Icon", "Phonics", "Meaning", "Sentence", "SentenceZh"],
        qfmt=(
            '<div class="tag tag-kid">{{Category}}</div>'
            '<div class="icon-kid">{{Icon}}</div>'
            '<div class="main">{{Word}}</div>'
            '<div class="sub">{{Phonics}}</div>'
        ),
        afmt=(
            '{{FrontSide}}<hr class="divider">'
            '<div class="meaning">{{Meaning}}</div>'
            '<div class="example-box">'
            '<div class="ex-primary">{{Sentence}}</div>'
            '<div class="ex-zh">{{SentenceZh}}</div>'
            '</div>'
        ),
        rows=[(w, c, ic, ph, m, s, sz) for (c, ic, w, ph, m, s, sz) in KIDS_G2_ENGLISH_100],
    )


if __name__ == "__main__":
    main()
