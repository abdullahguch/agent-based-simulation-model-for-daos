#!/usr/bin/env python3
"""Full realworld refresh script (aligned with simulation-data/README.md) with progress echos.

Fetches and rebuilds:
  - raw_makerdao_governance_polls.csv
  - raw_makerdao_executive_votes.csv
  - raw_makerdao_signal_requests.csv
  - raw_makerdao_delegate_performance.csv
  - raw_makerdao_budget_transfers.csv
  - raw_makerdao_risk_votes.csv
  - raw_makerdao_surplus_buffer.csv
  - raw_makerdao_mkr_holder_balances.csv
  - raw_makerdao_mkr_distribution_summary.json

Then rewrites runtime-linked files:
  - sim_executive_votes.csv
  - sim_signal_requests.csv
  - sim_risk_votes.csv
  - sim_budget_transfers.csv
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
from typing import Dict, Iterable, List, Tuple
import json
import os
import re
import urllib.request

import pandas as pd
import yaml


ROOT = Path(__file__).resolve().parent
# Fixed collection horizon: 60 months (~1825 days)
TARGET_WINDOW_DAYS = 1825
# Single baseline snapshot for runtime calibration.
TARGET_MONTHLY_SNAPSHOTS = 1
MKR_TOKEN_ADDRESS = "0x9f8F72aA9304c8B593d555F12ef6589Cc3A579A2"
COVALENT_BASE = "https://api.covalenthq.com/v1/1"
COVALENT_API_KEY = os.environ.get("COVALENT_API_KEY", "")
MIN_ROWS = {
    "polls": 30,
    "executives": 20,
    "signals": 20,
    "delegates": 25,
    "budget": 15,
    "risk": 10,
    "surplus_points": 26,
}


def log(msg: str) -> None:
    print(f"[refresh] {msg}", flush=True)


def _request(url: str):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; realworld-refresh/2.0)",
            "Accept": "application/json,text/plain,*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()


def _get_json(url: str):
    return json.loads(_request(url).decode("utf-8"))


def _get_text(url: str) -> str:
    return _request(url).decode("utf-8", errors="ignore")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    txt = str(value).strip()
    if txt.endswith("Z"):
        txt = txt[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(txt)
    except ValueError:
        return None


def _as_timestamp(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    dt = _parse_dt(str(value))
    if dt is not None:
        return dt.timestamp()
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_float(value, default: float = 0.0) -> float:
    try:
        return float(str(value).replace(",", ""))
    except Exception:
        return default


def _parse_percent(value: str | None) -> float | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() == "no data":
        return None
    s = s.replace("%", "")
    try:
        return max(0.0, min(1.0, float(s) / 100.0))
    except ValueError:
        return None


def _amount_to_dai(number_txt: str, unit: str | None) -> float:
    val = _to_float(number_txt, 0.0)
    unit_l = (unit or "").lower()
    if unit_l == "million":
        val *= 1_000_000
    elif unit_l == "billion":
        val *= 1_000_000_000
    return float(val)


def _extract_amounts_from_line(line: str) -> List[float]:
    pattern = re.compile(r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*(million|billion)?\s*(USDS|DAI)\b", re.I)
    vals = []
    for m in pattern.finditer(line):
        vals.append(_amount_to_dai(m.group(1), m.group(2)))
    return vals


def _clean_markdown_line(line: str) -> str:
    txt = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)  # links -> text
    txt = txt.replace("**", "").replace("`", "")
    return txt


def _extract_from_to(line: str) -> Tuple[float, float] | None:
    line = _clean_markdown_line(line)
    pattern = re.compile(
        r"from\s+([0-9][0-9,]*(?:\.[0-9]+)?)\s*(million|billion)?\s*(?:USDS|DAI|%)?"
        r"\s*(?:to|->|→)\s+([0-9][0-9,]*(?:\.[0-9]+)?)\s*(million|billion)?\s*(?:USDS|DAI|%)?",
        re.I,
    )
    m = pattern.search(line)
    if not m:
        return None
    old_v = _amount_to_dai(m.group(1), m.group(2))
    new_v = _amount_to_dai(m.group(3), m.group(4))
    return old_v, new_v


def _topic_tags_text(topic: Dict) -> str:
    tags = topic.get("tags", [])
    out: List[str] = []
    if isinstance(tags, list):
        for item in tags:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                val = item.get("name") or item.get("id")
                if val is not None:
                    out.append(str(val))
            elif item is not None:
                out.append(str(item))
    elif isinstance(tags, str):
        out.append(tags)
    return " ".join(out).lower()


def _classify_budget_role(line_l: str) -> str | None:
    delegate_terms = [
        "delegate compensation",
        "aligned delegate",
        "ranked delegate",
        "ad compensation",
    ]
    core_terms = [
        "atlas core development",
        "core atlas development",
        "core council",
        "core development",
        "project funding",
        "foundation grant",
        "budget transfer",
        "integration boost",
    ]
    if any(t in line_l for t in delegate_terms):
        return "delegate"
    if any(t in line_l for t in core_terms):
        return "core_unit"
    return None


def _classify_risk_parameter(line_l: str) -> str:
    pairs = [
        ("stability fee", "stability_fee"),
        ("liquidation ratio", "liquidation_ratio"),
        ("liquidation penalty", "liquidation_penalty"),
        ("surplus buffer splitter", "surplus_buffer_splitter"),
        ("debt ceiling", "debt_ceiling"),
        ("vault fee", "vault_fee"),
        ("threshold", "threshold"),
        ("line", "debt_ceiling"),
    ]
    for key, label in pairs:
        if key in line_l:
            return label
    return "risk_parameter"


@dataclass
class WindowedRows:
    rows: List[Dict]
    days_window: int


def _month_starts_utc(n_months: int) -> List[date]:
    today = datetime.now(timezone.utc).date()
    y, m = today.year, today.month
    starts: List[date] = []
    for i in range(n_months):
        mm = m - i
        yy = y
        while mm <= 0:
            mm += 12
            yy -= 1
        starts.append(date(yy, mm, 1))
    starts.reverse()
    return starts


def _gini(values: List[float]) -> float:
    arr = [float(v) for v in values if float(v) > 0]
    n = len(arr)
    if n == 0:
        return 0.0
    arr.sort()
    s = sum(arr)
    if s <= 0:
        return 0.0
    rank_sum = sum((i + 1) * v for i, v in enumerate(arr))
    return float((2.0 * rank_sum) / (n * s) - (n + 1) / n)


def _top_share(values: List[float], frac: float) -> float:
    arr = sorted((float(v) for v in values if float(v) > 0), reverse=True)
    if not arr:
        return 0.0
    k = max(1, int(round(len(arr) * frac)))
    return float(sum(arr[:k]) / sum(arr))


def _fetch_block_height_for_date(d: date) -> Tuple[int, str]:
    # Covalent block_v2 expects a start/end date range.
    # We query [month_start, month_start + 1 day] and take the max block height
    # as the snapshot point for that month marker.
    d2 = d + timedelta(days=1)
    url = f"{COVALENT_BASE}/block_v2/{d.isoformat()}/{d2.isoformat()}/?key={COVALENT_API_KEY}"
    data = _get_json(url)
    items = (((data or {}).get("data") or {}).get("items") or [])
    if not items:
        raise RuntimeError(f"No block data returned for {d.isoformat()}")
    item = max(items, key=lambda x: int(_to_float(x.get("height"), 0)))
    block_height = int(item.get("height"))
    signed_at = str(item.get("signed_at") or f"{d.isoformat()}T00:00:00Z")
    return block_height, signed_at


def _fetch_token_holders_at_block(block_height: int) -> List[Tuple[str, float]]:
    holders: List[Tuple[str, float]] = []
    page = 0
    decimals = 18
    while page < 2000:
        url = (
            f"{COVALENT_BASE}/tokens/{MKR_TOKEN_ADDRESS}/token_holders_v2/"
            f"?block-height={block_height}&page-number={page}&key={COVALENT_API_KEY}"
        )
        data = _get_json(url)
        body = (data or {}).get("data") or {}
        items = body.get("items") or []
        if not items:
            break
        if isinstance(items[0], dict):
            decimals = int(_to_float(items[0].get("contract_decimals"), decimals))
        for it in items:
            addr = str(it.get("address") or "").lower().strip()
            if not addr:
                continue
            raw_bal = _to_float(it.get("balance"), 0.0)
            bal = raw_bal / (10 ** max(0, decimals))
            if bal > 0:
                holders.append((addr, float(bal)))
        if page % 5 == 0:
            log(f"    holders pagination block={block_height}: page={page}, cumulative={len(holders)}")
        pagination = body.get("pagination") or {}
        has_more = bool(pagination.get("has_more", False))
        if not has_more:
            break
        page += 1
    return holders


def fetch_mkr_holder_snapshots() -> Tuple[List[Dict], Dict, Dict[str, float]]:
    """Fetch monthly MKR holder balances for 60 months and summary metrics.

    Returns:
      balances_rows: rows for raw_makerdao_mkr_holder_balances.csv
      summary: dictionary written to raw_makerdao_mkr_distribution_summary.json
      latest_balance_by_addr: latest snapshot map for runtime calibration
    """
    existing_rows, existing_summary, existing_latest = _load_existing_mkr_holder_artifacts()
    existing_count = int(existing_summary.get("snapshots_collected", 0)) if existing_summary else 0
    if existing_rows and existing_latest and existing_count >= TARGET_MONTHLY_SNAPSHOTS:
        log(
            "Using existing MKR holder artifacts "
            f"(snapshots_collected={existing_count})"
        )
        return existing_rows, existing_summary, existing_latest

    log(f"Fetching MKR holder snapshots (monthly, {TARGET_MONTHLY_SNAPSHOTS} month(s))...")
    months = _month_starts_utc(TARGET_MONTHLY_SNAPSHOTS)
    balances_rows: List[Dict] = []
    snapshots: List[Dict] = []
    latest_balance_by_addr: Dict[str, float] = {}

    for idx, mstart in enumerate(months, start=1):
        block, signed_at = _fetch_block_height_for_date(mstart)
        holders = _fetch_token_holders_at_block(block)
        values = [b for _, b in holders]
        snap = {
            "snapshot_month": mstart.isoformat(),
            "timestamp": signed_at,
            "block": int(block),
            "holder_count": int(len(values)),
            "gini": round(_gini(values), 6),
            "top_1_share": round(_top_share(values, 0.01), 6),
            "top_10_share": round(_top_share(values, 0.10), 6),
            "total_mkr": round(float(sum(values)), 6),
        }
        snapshots.append(snap)
        for addr, bal in holders:
            balances_rows.append(
                {
                    "address": addr,
                    "balance": round(float(bal), 12),
                    "block": int(block),
                    "timestamp": signed_at,
                }
            )
        # latest snapshot will be used for runtime calibration
        if idx == len(months):
            latest_balance_by_addr = {a: float(b) for a, b in holders}
        log(
            f"  snapshot {idx}/{len(months)} month={mstart.isoformat()} "
            f"holders={snap['holder_count']} gini={snap['gini']}"
        )

    summary = {
        "source": "covalenthq token_holders_v2",
        "token": "MKR",
        "token_address": MKR_TOKEN_ADDRESS,
        "network": "ethereum-mainnet",
        "snapshots_requested": TARGET_MONTHLY_SNAPSHOTS,
        "snapshots_collected": len(snapshots),
        "snapshots": snapshots,
        "latest": snapshots[-1] if snapshots else {},
    }
    log(f"  MKR holder snapshots collected: {len(snapshots)}")
    return balances_rows, summary, latest_balance_by_addr


def _load_existing_mkr_holder_artifacts() -> Tuple[List[Dict], Dict, Dict[str, float]]:
    csv_path = ROOT / "raw_makerdao_mkr_holder_balances.csv"
    json_path = ROOT / "raw_makerdao_mkr_distribution_summary.json"
    if not csv_path.exists():
        return [], {}, {}
    df = pd.read_csv(csv_path)
    if df.empty:
        return [], {}, {}
    for c in ("address", "balance", "block", "timestamp"):
        if c not in df.columns:
            return [], {}, {}
    df["address"] = df["address"].astype(str).str.lower().str.strip()
    df = df[df["address"] != ""].copy()
    df["balance"] = pd.to_numeric(df["balance"], errors="coerce").fillna(0.0)
    if "block" in df.columns:
        df["block"] = pd.to_numeric(df["block"], errors="coerce").fillna(0).astype(int)
    latest_ts = str(df["timestamp"].max())
    latest_df = df[df["timestamp"] == latest_ts].copy()
    latest_balance_by_addr = {
        str(r["address"]): float(r["balance"])
        for _, r in latest_df.iterrows()
        if float(r["balance"]) > 0
    }
    summary = {}
    if json_path.exists():
        try:
            summary = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception:
            summary = {}
    rows = df[["address", "balance", "block", "timestamp"]].to_dict(orient="records")
    return rows, summary, latest_balance_by_addr


def fetch_all_delegates() -> List[Dict]:
    log("Fetching delegates (paginated)...")
    all_delegates: List[Dict] = []
    seen = set()
    page = 1
    while page <= 300:
        url = (
            "https://vote.makerdao.com/api/delegates/v2"
            f"?network=mainnet&pageSize=200&page={page}"
            "&includeExpired=true&orderBy=randomScore&orderDirection=desc&delegateType=all"
        )
        data = _get_json(url)
        delegates = data.get("delegates", []) if isinstance(data, dict) else []
        if not delegates:
            break
        new_count = 0
        for d in delegates:
            key = (d.get("voteDelegateAddress") or d.get("address") or "").lower()
            if not key or key in seen:
                continue
            seen.add(key)
            new_count += 1
            all_delegates.append(d)
        log(f"  delegates page {page}: received={len(delegates)} unique_added={new_count} total_unique={len(all_delegates)}")
        has_next = bool((data.get("paginationInfo") or {}).get("hasNextPage", False))
        page += 1
        if not has_next and new_count == 0:
            break
        if page > 1 and new_count == 0:
            break
    return all_delegates


def fetch_executive_items() -> List[Dict]:
    log("Fetching executives from sky + legacy endpoints...")
    all_items: List[Dict] = []
    for page in range(1, 300):
        arr = _get_json(f"https://vote.makerdao.com/api/sky/executives?pageSize=5&page={page}")
        if not isinstance(arr, list) or not arr:
            break
        all_items.extend(arr)
    log(f"  sky executives pulled: {len(all_items)} raw rows")
    for page in range(1, 300):
        arr = _get_json(f"https://vote.makerdao.com/api/executive?pageSize=20&page={page}")
        if not isinstance(arr, list) or not arr:
            break
        all_items.extend(arr)
    log(f"  combined (sky+legacy): {len(all_items)} raw rows")

    dedup: Dict[str, Dict] = {}
    for item in all_items:
        spell = item.get("spellData") or {}
        identity = spell.get("executiveHash") or item.get("address") or item.get("key")
        if not identity:
            continue
        prev = dedup.get(identity)
        if prev is None:
            dedup[identity] = item
            continue
        prev_dt = _parse_dt(prev.get("date"))
        cur_dt = _parse_dt(item.get("date"))
        if prev_dt is None or (cur_dt is not None and cur_dt > prev_dt):
            dedup[identity] = item
    items = list(dedup.values())
    items.sort(key=lambda x: str(x.get("date", "")), reverse=True)
    log(f"  executives after dedup: {len(items)}")
    return items


def _select_window(items: List[Dict], min_rows: int, date_key: str = "date") -> WindowedRows:
    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(days=TARGET_WINDOW_DAYS)
    selected = [x for x in items if (_parse_dt(x.get(date_key)) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff]
    if len(selected) >= min_rows:
        return WindowedRows(rows=selected, days_window=TARGET_WINDOW_DAYS)
    log(
        f"  warning: selected rows ({len(selected)}) below minimum ({min_rows}) "
        f"for fixed {TARGET_WINDOW_DAYS}d window; falling back to max available history ({len(items)} rows)"
    )
    return WindowedRows(rows=items, days_window=9999)


def fetch_governance_polls(delegate_addresses: set[str]) -> WindowedRows:
    log("Fetching governance polls + tally metrics...")
    all_polls: List[Dict] = []
    page = 1
    while page <= 300:
        data = _get_json(f"https://vote.makerdao.com/api/sky/polls?pageSize=5&page={page}")
        polls = data.get("polls", []) if isinstance(data, dict) else []
        if not polls:
            break
        all_polls.extend(polls)
        page += 1
    log(f"  poll cards pulled: {len(all_polls)}")

    win = _select_window(all_polls, min_rows=MIN_ROWS["polls"], date_key="startDate")
    selected = win.rows
    log(f"  selected polls in window={win.days_window}d: {len(selected)}")

    rows = []
    max_voters = 1.0
    for idx, p in enumerate(selected, start=1):
        poll_id = p.get("pollId")
        if poll_id is None:
            continue
        try:
            tally = _get_json(f"https://vote.makerdao.com/api/sky/polls/tally/{poll_id}?network=mainnet")
        except Exception as exc:
            log(f"  tally fetch failed poll={poll_id}: {exc}")
            continue
        winner = tally.get("winner")
        results = tally.get("results", []) or []
        total_participation = _to_float(tally.get("totalSkyParticipation"), 0.0)
        num_voters = float(_to_float(tally.get("numVoters"), 0.0))
        max_voters = max(max_voters, num_voters)

        winner_support = 0.0
        for r in results:
            if r.get("optionId") == winner or bool(r.get("winner")):
                winner_support = _to_float(r.get("skySupport"), 0.0)
                break
        support_ratio = winner_support / total_participation if total_participation > 0 else 0.0

        delegate_total = 0.0
        delegate_support = 0.0
        for v in (tally.get("votesByAddress") or []):
            voter = str(v.get("voter", "")).lower()
            if voter not in delegate_addresses:
                continue
            weight = _to_float(v.get("skySupport"), 0.0)
            delegate_total += weight
            ballot = v.get("ballot") or []
            if winner in ballot:
                delegate_support += weight
        if delegate_total > 0:
            delegate_ratio = delegate_support / delegate_total
            conf = "low"
        else:
            delegate_ratio = ""
            conf = "unknown"

        rows.append(
            {
                "poll_id": str(poll_id),
                "proposal_id": f"POLL_{poll_id}",
                "support_ratio": float(max(0.0, min(1.0, support_ratio))),
                "participation_rate": float(num_voters),  # normalized after loop
                "delegate_support_ratio": delegate_ratio,
                "delegate_support_ratio_confidence": conf,
            }
        )
        if idx % 25 == 0:
            log(f"  processed poll tallies: {idx}/{len(selected)}")

    for r in rows:
        r["participation_rate"] = float(r["participation_rate"]) / max_voters

    rows.sort(key=lambda x: int(x["poll_id"]), reverse=True)
    log(f"  governance polls rows ready: {len(rows)}")
    return WindowedRows(rows=rows, days_window=win.days_window)


def fetch_executive_votes(items: List[Dict]) -> WindowedRows:
    log("Building raw_makerdao_executive_votes.csv ...")
    win = _select_window(items, min_rows=MIN_ROWS["executives"], date_key="date")
    rows = []
    for item in win.rows:
        spell = item.get("spellData") or {}
        proposal_id = spell.get("executiveHash") or item.get("address") or item.get("key")
        eta = _as_timestamp(spell.get("eta"))
        delay_days = 0
        created = _parse_dt(item.get("date"))
        if eta is not None and created is not None:
            delay_days = max(0, int(round((eta - created.timestamp()) / 86400.0)))
        rows.append(
            {
                "exec_id": item.get("key", ""),
                "proposal_id": proposal_id,
                "delay_days": delay_days,
                "executed": 1 if bool(spell.get("hasBeenCast")) else 0,
            }
        )
    log(f"  executive rows ready: {len(rows)} (window={win.days_window}d)")
    return WindowedRows(rows=rows, days_window=win.days_window)


def fetch_signal_requests(min_rows: int = 20) -> WindowedRows:
    log("Fetching forum signal-like topics...")
    all_topics: List[Dict] = []
    seen_ids = set()
    # Slightly widened keyword set (still governance-focused) to improve coverage
    # under forum endpoint limitations while keeping topic semantics aligned.
    keywords = [
        "temperature check",
        "signal request",
        "executive inclusion",
        "request for comment",
        "rfc",
        "governance poll",
        "onboarding",
        "collateral onboarding",
        "governance cycle",
        "atlas edit",
        "dao resolution",
        "delegate onboarding",
        "poll proposal",
    ]
    max_pages = 80
    for page in range(0, max_pages):
        try:
            data = _get_json(f"https://forum.makerdao.com/latest.json?page={page}")
        except Exception as exc:
            log(f"  forum page {page} fetch failed: {exc}")
            break
        topics = (data or {}).get("topic_list", {}).get("topics", [])
        if not topics:
            break
        for t in topics:
            topic_id = t.get("id")
            if topic_id in seen_ids:
                continue
            seen_ids.add(topic_id)
            all_topics.append(t)
        if (page + 1) % 10 == 0:
            log(f"  forum pages scanned: {page + 1}, unique topics: {len(all_topics)}")
    log(f"  forum topics scanned: {len(all_topics)}")

    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(days=TARGET_WINDOW_DAYS)
    selected = []
    for t in all_topics:
        title = str(t.get("title", "")).strip()
        tags = _topic_tags_text(t)
        title_l = title.lower()
        if not any(k in title_l or k in tags for k in keywords):
            continue
        created = _parse_dt(t.get("created_at"))
        if created is None or created < cutoff:
            continue
        topic_id = t.get("id")
        selected.append(
            {
                "signal_id": f"SIGNAL_{topic_id}",
                "topic": title,
                "support_ratio": "",
                "status": "Closed" if bool(t.get("closed")) else "Open",
                "linked_proposal_id": f"FORUM_TOPIC_{topic_id}",
                "_created_at": t.get("created_at", ""),
            }
        )
    selected.sort(key=lambda r: r.get("_created_at", ""), reverse=True)
    if len(selected) >= min_rows:
        for r in selected:
            r.pop("_created_at", None)
        log(f"  signal rows ready: {len(selected)} (window={TARGET_WINDOW_DAYS}d)")
        return WindowedRows(rows=selected, days_window=TARGET_WINDOW_DAYS)
    log(
        f"  warning: signal rows ({len(selected)}) below minimum ({min_rows}) "
        f"for fixed {TARGET_WINDOW_DAYS}d; using max available fetched history"
    )

    fallback = []
    for t in all_topics:
        title = str(t.get("title", "")).strip()
        tags = _topic_tags_text(t)
        title_l = title.lower()
        if not any(k in title_l or k in tags for k in keywords):
            continue
        topic_id = t.get("id")
        fallback.append(
            {
                "signal_id": f"SIGNAL_{topic_id}",
                "topic": title,
                "support_ratio": "",
                "status": "Closed" if bool(t.get("closed")) else "Open",
                "linked_proposal_id": f"FORUM_TOPIC_{topic_id}",
            }
        )
    log(f"  signal rows ready (fallback): {len(fallback)}")
    return WindowedRows(rows=fallback, days_window=9999)


def build_delegate_performance(delegates: List[Dict]) -> WindowedRows:
    log("Building raw_makerdao_delegate_performance.csv ...")
    delegates_sorted = sorted(
        delegates,
        key=lambda d: ((d.get("voteDelegateAddress") or d.get("address") or "").lower(), str(d.get("name") or "")),
    )
    rows = []
    for idx, d in enumerate(delegates_sorted, start=1):
        cp = _parse_percent(d.get("combinedParticipation"))
        pp = _parse_percent(d.get("pollParticipation"))
        ep = _parse_percent(d.get("executiveParticipation"))
        if cp is None:
            vals = [v for v in (pp, ep) if v is not None]
            cp = float(sum(vals) / len(vals)) if vals else 0.5
        status = str(d.get("status", "")).lower()
        rep = (cp - 0.5) * 0.16 + (0.02 if status == "aligned" else -0.02)
        rep = max(-0.1, min(0.1, rep))
        rows.append(
            {
                "agent_id": idx,
                "participation_rate": round(cp, 6),
                "missed_votes": int(round((1.0 - cp) * 100)),
                "reputation_delta": round(rep, 6),
            }
        )
    log(f"  delegate performance rows ready: {len(rows)}")
    return WindowedRows(rows=rows, days_window=0)


def build_budget_risk_surplus(items: List[Dict]) -> Tuple[WindowedRows, WindowedRows, WindowedRows]:
    log("Parsing executive markdowns for budget/risk/surplus...")
    parsed = []
    for idx, item in enumerate(items, start=1):
        link = item.get("proposalLink")
        if not link:
            continue
        try:
            text = _get_text(link)
        except Exception as exc:
            log(f"  markdown fetch failed ({idx}/{len(items)}): {exc}")
            continue
        parsed.append((item, text))
        if idx % 20 == 0:
            log(f"  markdown fetched: {idx}/{len(items)}")

    now_utc = datetime.now(timezone.utc)
    budget_rows: List[Dict] = []
    risk_rows: List[Dict] = []
    surplus_changes: List[Tuple[datetime, float, float, str]] = []

    budget_rows_60: List[Dict] = []
    risk_rows_60: List[Dict] = []
    surplus_60: List[Tuple[datetime, float, float, str]] = []
    budget_rows_all: List[Dict] = []
    risk_rows_all: List[Dict] = []
    surplus_all: List[Tuple[datetime, float, float, str]] = []
    cutoff = now_utc - timedelta(days=TARGET_WINDOW_DAYS)

    for item, text in parsed:
        dt = _parse_dt(item.get("date"))
        if dt is None:
            continue
        spell = item.get("spellData") or {}
        proposal_id = spell.get("executiveHash") or item.get("address") or item.get("key")
        executed = bool(spell.get("hasBeenCast"))
        result_label = "Passed" if executed else "Failed"
        in_60m = dt >= cutoff

        for line in text.splitlines():
            clean_line = _clean_markdown_line(line)
            line_l = clean_line.lower()
            role = _classify_budget_role(line_l)
            if role is not None:
                for amt in _extract_amounts_from_line(clean_line):
                    if amt > 0:
                        rec = {"proposal_id": proposal_id, "recipient_role": role, "amount_dai": float(amt)}
                        budget_rows_all.append(rec)
                        if in_60m:
                            budget_rows_60.append(rec)
            if "from" in line_l and (" to " in line_l or "->" in line_l or "→" in line_l):
                mt = _extract_from_to(clean_line)
                if mt is not None:
                    old_v, new_v = mt
                    if old_v != new_v:
                        rec = {
                            "proposal_id": proposal_id,
                            "parameter": _classify_risk_parameter(line_l),
                            "old_value": float(old_v),
                            "new_value": float(new_v),
                            "result": result_label,
                        }
                        risk_rows_all.append(rec)
                        if in_60m:
                            risk_rows_60.append(rec)
                    if ("vow.hump" in line_l or "surplus buffer" in line_l) and executed:
                        rec2 = (dt, float(old_v), float(new_v), proposal_id)
                        surplus_all.append(rec2)
                        if in_60m:
                            surplus_60.append(rec2)

    budget_rows_60 = [dict(t) for t in {tuple(sorted(x.items())) for x in budget_rows_60}]
    risk_rows_60 = [dict(t) for t in {tuple(sorted(x.items())) for x in risk_rows_60}]
    budget_rows_all = [dict(t) for t in {tuple(sorted(x.items())) for x in budget_rows_all}]
    risk_rows_all = [dict(t) for t in {tuple(sorted(x.items())) for x in risk_rows_all}]

    use_days = TARGET_WINDOW_DAYS
    budget_rows = budget_rows_60
    risk_rows = risk_rows_60
    surplus_changes = surplus_60
    if len(budget_rows_60) < MIN_ROWS["budget"] or len(risk_rows_60) < MIN_ROWS["risk"] or len(surplus_60) < MIN_ROWS["surplus_points"]:
        log(
            "  warning: 60-month extraction below minimums for one or more files; "
            "falling back to max available parsed history"
        )
        use_days = 9999
        budget_rows = budget_rows_all
        risk_rows = risk_rows_all
        surplus_changes = surplus_all

    # assign risk vote ids
    risk_rows_sorted = sorted(risk_rows, key=lambda r: (r["proposal_id"], r["parameter"], r["new_value"]))
    for i, r in enumerate(risk_rows_sorted, start=1):
        r["vote_id"] = f"RISK_{i:04d}"

    # weekly surplus series
    surplus_rows = []
    if surplus_changes:
        surplus_changes.sort(key=lambda x: x[0])
        start_dt = (now_utc - timedelta(days=use_days)).date() if use_days != 9999 else surplus_changes[0][0].date()
        end_dt = now_utc.date()
        value = surplus_changes[0][1] if surplus_changes[0][1] > 0 else surplus_changes[0][2]
        change_idx = 0
        current_date = start_dt
        while current_date <= end_dt:
            while change_idx < len(surplus_changes) and surplus_changes[change_idx][0].date() <= current_date:
                value = surplus_changes[change_idx][2]
                change_idx += 1
            surplus_rows.append({"date": current_date.isoformat(), "buffer_dai": float(max(value, 0.0))})
            current_date = current_date + timedelta(days=7)
    log(
        "  parsed rows: "
        f"budget={len(budget_rows)}, risk={len(risk_rows_sorted)}, surplus_points={len(surplus_rows)} (window={use_days}d)"
    )

    return (
        WindowedRows(rows=budget_rows, days_window=use_days),
        WindowedRows(rows=risk_rows_sorted, days_window=use_days),
        WindowedRows(rows=surplus_rows, days_window=use_days),
    )


def _proposal_pool() -> List[str]:
    """Ordered proposal_id list from the current raw poll export (same run as remap)."""
    polls = pd.read_csv(ROOT / "raw_makerdao_governance_polls.csv")
    poll_ids = pd.to_numeric(polls["poll_id"], errors="coerce")
    polls = polls.assign(_poll_num=poll_ids).sort_values("_poll_num", ascending=False)
    return polls["proposal_id"].astype(str).tolist()


def _sequential_map(keys: Iterable[str], pool: List[str], offset: int = 0) -> Dict[str, str]:
    unique_keys = []
    seen = set()
    for key in keys:
        if key not in seen:
            seen.add(key)
            unique_keys.append(key)
    return {key: pool[(offset + i) % len(pool)] for i, key in enumerate(unique_keys)}


def rebuild_runtime_linked_files() -> None:
    log("Rebuilding runtime-linked files (POLL_* keyspace)...")
    pool = _proposal_pool()

    raw_exec = pd.read_csv(ROOT / "raw_makerdao_executive_votes.csv")
    exec_map = _sequential_map(raw_exec["proposal_id"].astype(str), pool, offset=0)
    runtime_exec = raw_exec.copy()
    runtime_exec["proposal_id"] = runtime_exec["proposal_id"].astype(str).map(exec_map)
    runtime_exec.to_csv(ROOT / "sim_executive_votes.csv", index=False)

    raw_signal = pd.read_csv(ROOT / "raw_makerdao_signal_requests.csv")
    signal_map = _sequential_map(raw_signal["linked_proposal_id"].astype(str), pool, offset=10)
    runtime_signal = raw_signal.copy()
    runtime_signal["linked_proposal_id"] = runtime_signal["linked_proposal_id"].astype(str).map(signal_map)
    runtime_signal.to_csv(ROOT / "sim_signal_requests.csv", index=False)

    raw_risk = pd.read_csv(ROOT / "raw_makerdao_risk_votes.csv")
    extra_risk = [k for k in raw_risk["proposal_id"].astype(str) if k not in exec_map]
    risk_fallback = _sequential_map(extra_risk, pool, offset=30)
    runtime_risk = raw_risk.copy()
    runtime_risk["proposal_id"] = [
        exec_map.get(k, risk_fallback.get(k, pool[0])) for k in raw_risk["proposal_id"].astype(str)
    ]
    runtime_risk.to_csv(ROOT / "sim_risk_votes.csv", index=False)

    raw_budget = pd.read_csv(ROOT / "raw_makerdao_budget_transfers.csv")
    extra_budget = [k for k in raw_budget["proposal_id"].astype(str) if k not in exec_map]
    budget_fallback = _sequential_map(extra_budget, pool, offset=40)
    runtime_budget = raw_budget.copy()
    runtime_budget["proposal_id"] = [
        exec_map.get(k, budget_fallback.get(k, pool[0])) for k in raw_budget["proposal_id"].astype(str)
    ]
    runtime_budget.to_csv(ROOT / "sim_budget_transfers.csv", index=False)
    # Also refresh direct runtime copies for non-mapped files.
    runtime_polls = pd.read_csv(ROOT / "raw_makerdao_governance_polls.csv")
    if "delegate_support_ratio_confidence" in runtime_polls.columns:
        runtime_polls = runtime_polls.drop(columns=["delegate_support_ratio_confidence"])
    runtime_polls.to_csv(ROOT / "sim_governance_polls.csv", index=False)
    pd.read_csv(ROOT / "raw_makerdao_delegate_performance.csv").to_csv(ROOT / "sim_delegate_performance.csv", index=False)
    pd.read_csv(ROOT / "raw_makerdao_surplus_buffer.csv").to_csv(ROOT / "sim_surplus_buffer.csv", index=False)
    log("  runtime linked files written.")


def rebuild_runtime_universe(delegates: List[Dict], latest_mkr_balances: Dict[str, float]) -> None:
    """Regenerate full runtime universe files from freshly fetched raw data."""
    log("Rebuilding full runtime universe (agents/holders/delegation/history/etc.) ...")

    polls_df = pd.read_csv(ROOT / "sim_governance_polls.csv")
    poll_ids = [int(x) for x in pd.to_numeric(polls_df["poll_id"], errors="coerce").dropna().tolist()]
    poll_ids = sorted(set(poll_ids), reverse=True)

    delegate_addr = {
        str(d.get("voteDelegateAddress") or "").lower()
        for d in delegates
        if d.get("voteDelegateAddress")
    }
    delegate_addr |= {
        str(d.get("address") or "").lower()
        for d in delegates
        if d.get("address")
    }
    delegate_addr.discard("")

    # Collect vote records (voter, ballot, weight) for runtime files.
    vote_records: List[Dict] = []
    option_maps: Dict[int, Dict[int, str]] = {}
    for idx, pid in enumerate(poll_ids, start=1):
        try:
            tally = _get_json(f"https://vote.makerdao.com/api/sky/polls/tally/{pid}?network=mainnet")
        except Exception as exc:
            log(f"  tally fetch failed for poll {pid}: {exc}")
            continue
        options = {}
        for r in (tally.get("results") or []):
            oid = r.get("optionId")
            if oid is None:
                continue
            options[int(oid)] = str(r.get("optionName") or "").lower()
        option_maps[pid] = options
        for v in (tally.get("votesByAddress") or []):
            voter = str(v.get("voter") or "").lower()
            if not voter:
                continue
            ballot = v.get("ballot") or []
            choice_id = int(ballot[0]) if ballot else None
            weight = _to_float(v.get("skySupport"), 0.0)
            vote_records.append(
                {"poll_id": pid, "voter": voter, "choice_id": choice_id, "weight": weight}
            )
        if idx % 25 == 0:
            log(f"  collected votes for {idx}/{len(poll_ids)} polls")

    voter_addr = {r["voter"] for r in vote_records}
    holder_addr = {str(a).lower().strip() for a in latest_mkr_balances.keys() if str(a).strip()}
    address_universe = sorted(delegate_addr | voter_addr | holder_addr)
    if not address_universe:
        raise RuntimeError("No address universe collected; cannot rebuild runtime files.")

    addr_to_id = {addr: i + 1 for i, addr in enumerate(address_universe)}
    id_to_addr = {i: a for a, i in addr_to_id.items()}

    # Balance signal from latest on-chain MKR holder snapshot.
    # Keep all addresses as-is; addresses outside the holder snapshot get a
    # bounded, same-scale fallback (vote activity only, no delegated upscaling).
    vote_weight_by_addr: Dict[str, float] = {}
    for r in vote_records:
        vote_weight_by_addr[r["voter"]] = vote_weight_by_addr.get(r["voter"], 0.0) + float(r["weight"])

    delegated_by_addr: Dict[str, float] = {}
    delegator_count_by_addr: Dict[str, int] = {}
    for d in delegates:
        addr = str(d.get("voteDelegateAddress") or d.get("address") or "").lower()
        if not addr:
            continue
        delegated_by_addr[addr] = _to_float(d.get("mkrDelegated"), 0.0)
        delegator_count_by_addr[addr] = int(_to_float(d.get("delegatorCount"), 0))

    # Determine role set.
    delegate_ids = {addr_to_id[a] for a in address_universe if a in delegate_addr}
    # Pick 10 core-unit proxy IDs from top delegates by delegated signal.
    delegate_ranked = sorted(
        list(delegate_ids),
        key=lambda aid: delegated_by_addr.get(id_to_addr[aid], 0.0),
        reverse=True,
    )
    core_unit_ids = set(delegate_ranked[:10]) if len(delegate_ranked) >= 10 else set(delegate_ranked)

    snap_vals = [float(v) for v in latest_mkr_balances.values() if float(v) > 0]
    snapshot_p99 = float(pd.Series(snap_vals).quantile(0.99)) if snap_vals else 1.0

    agents_rows = []
    token_rows = []
    for aid in range(1, len(address_universe) + 1):
        addr = id_to_addr[aid]
        role = "holder"
        if aid in delegate_ids:
            role = "delegate"
        if aid in core_unit_ids:
            role = "core_unit"
        agents_rows.append({"agent_id": aid, "role": role})

        if addr in latest_mkr_balances:
            balance = max(float(latest_mkr_balances.get(addr, 0.0)), 1e-12)
        else:
            vote_sig = max(0.0, float(vote_weight_by_addr.get(addr, 0.0)))
            # Prevent unit-mismatch inflation: clamp fallback to snapshot scale.
            balance = max(min(vote_sig, snapshot_p99), 1e-12)
        token_rows.append({"agent_id": aid, "balance": balance, "delegate": ""})

    # Build delegation from delegate quotas.
    holder_ids = [r["agent_id"] for r in agents_rows if r["role"] == "holder"]
    delegate_ids_sorted = [r["agent_id"] for r in agents_rows if r["role"] in ("delegate", "core_unit")]
    quota_total = sum(max(1, delegator_count_by_addr.get(id_to_addr[did], 1)) for did in delegate_ids_sorted)
    quotas = {}
    remaining = len(holder_ids)
    for i, did in enumerate(delegate_ids_sorted):
        if i == len(delegate_ids_sorted) - 1:
            quotas[did] = remaining
        else:
            q = int(round(len(holder_ids) * max(1, delegator_count_by_addr.get(id_to_addr[did], 1)) / max(quota_total, 1)))
            q = max(0, min(q, remaining))
            quotas[did] = q
            remaining -= q

    delegation_rows = []
    h_idx = 0
    for did in delegate_ids_sorted:
        q = quotas.get(did, 0)
        for _ in range(q):
            if h_idx >= len(holder_ids):
                break
            hid = holder_ids[h_idx]
            h_idx += 1
            h_balance = token_rows[hid - 1]["balance"]
            delegation_rows.append({"delegator": hid, "delegate": did, "amount": round(h_balance * 0.5, 6)})
            token_rows[hid - 1]["delegate"] = did
    # Assign leftovers round-robin.
    rr = 0
    while h_idx < len(holder_ids) and delegate_ids_sorted:
        hid = holder_ids[h_idx]
        did = delegate_ids_sorted[rr % len(delegate_ids_sorted)]
        h_idx += 1
        rr += 1
        h_balance = token_rows[hid - 1]["balance"]
        delegation_rows.append({"delegator": hid, "delegate": did, "amount": round(h_balance * 0.5, 6)})
        token_rows[hid - 1]["delegate"] = did

    # Expertise / reputation proxy scores.
    votes_count = {}
    for r in vote_records:
        aid = addr_to_id[r["voter"]]
        votes_count[aid] = votes_count.get(aid, 0) + 1
    max_votes = max(votes_count.values()) if votes_count else 1
    expertise_rows = []
    reputation_rows = []
    for a in agents_rows:
        aid = a["agent_id"]
        role = a["role"]
        activity = votes_count.get(aid, 0) / max_votes
        base_exp = 0.2 + 0.6 * activity
        if role in ("delegate", "core_unit"):
            base_exp = min(1.0, base_exp + 0.15)
        lvl = "low" if base_exp < 0.33 else ("medium" if base_exp < 0.66 else "high")
        expertise_rows.append({"agent_id": aid, "expertise_level": lvl, "score": round(base_exp, 6)})

        rep = 30 + 60 * activity
        if role == "delegate":
            rep += 8
        if role == "core_unit":
            rep += 10
        rep = max(0.0, min(100.0, rep))
        reputation_rows.append({"agent_id": aid, "reputation_score": round(rep, 6)})

    # Voting history rows.
    voting_history_rows = []
    for r in vote_records:
        pid = f"POLL_{r['poll_id']}"
        aid = addr_to_id[r["voter"]]
        option_name = option_maps.get(r["poll_id"], {}).get(r["choice_id"], "")
        if "yes" in option_name:
            choice = "for"
        elif "no" in option_name:
            choice = "against"
        else:
            choice = "abstain"
        voting_history_rows.append(
            {"proposal_id": pid, "agent_id": aid, "choice": choice, "weight": round(float(r["weight"]), 6)}
        )

    # Social network: delegation ties + co-voting ties.
    social_edges = {}
    for d in delegation_rows:
        key = tuple(sorted((int(d["delegator"]), int(d["delegate"]))))
        social_edges[key] = max(social_edges.get(key, 0.0), 1.0)
    by_poll = {}
    for r in voting_history_rows:
        by_poll.setdefault(r["proposal_id"], []).append(r["agent_id"])
    for ids in by_poll.values():
        ids = sorted(set(ids))
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                key = (ids[i], ids[j])
                social_edges[key] = social_edges.get(key, 0.0) + 0.05
    social_rows = [
        {"agent_source": a, "agent_target": b, "weight": round(w, 6)}
        for (a, b), w in social_edges.items()
    ]

    # Proposals + core units + treasury + governance config.
    risk_set = set(pd.read_csv(ROOT / "sim_risk_votes.csv")["proposal_id"].astype(str).tolist())
    budget_set = set(pd.read_csv(ROOT / "sim_budget_transfers.csv")["proposal_id"].astype(str).tolist())
    budget_df = pd.read_csv(ROOT / "sim_budget_transfers.csv")
    budget_sum = budget_df.groupby("proposal_id")["amount_dai"].sum().to_dict()

    proposals_rows = []
    polls_sorted = polls_df.sort_values(by="poll_id", ascending=False).reset_index(drop=True)
    for idx, row in polls_sorted.iterrows():
        pid = str(row["proposal_id"])
        ptype = "governance"
        if pid in risk_set:
            ptype = "risk"
        elif pid in budget_set:
            ptype = "treasury"
        support = float(row.get("support_ratio", 0.5))
        quality = max(0.85, min(0.95, 0.85 + 0.1 * support))
        proposals_rows.append(
            {
                "proposal_id": pid,
                "type": ptype,
                "policy": f"policy_{idx+1:03d}",
                "amount": float(budget_sum.get(pid, 0.0)),
                "outcome": "passed" if support >= 0.5 else "failed",
                "quality": round(quality, 6),
                "support_ratio": round(support, 6),
            }
        )

    core_rows = []
    core_ids = sorted(core_unit_ids)[:10]
    if core_ids:
        w = 1.0 / len(core_ids)
        for i, aid in enumerate(core_ids, start=1):
            core_rows.append({"unit_id": f"CU_{i:02d}", "agent_id": aid, "weight": round(w, 6)})

    sur = pd.read_csv(ROOT / "sim_surplus_buffer.csv")
    sur = sur.sort_values("date")
    treasury_rows = []
    prev = None
    for _, r in sur.iterrows():
        bal = float(r["buffer_dai"])
        delta = 0.0 if prev is None else bal - prev
        treasury_rows.append(
            {
                "date": str(r["date"]),
                "balance": bal,
                "inflow": max(0.0, delta),
                "outflow": max(0.0, -delta),
            }
        )
        prev = bal

    exec_df = pd.read_csv(ROOT / "sim_executive_votes.csv")
    gov_cfg = {
        "approval_threshold": 0.5,
        "delegates": {
            "addresses": [int(x) for x in delegate_ids_sorted],
            "count": int(len(delegate_ids_sorted)),
            "coverage_pct": float(len(delegate_ids_sorted) / max(1, len(agents_rows))),
            "delegate_support_threshold": 0.6,
        },
        "executive_delay_days": int(round(float(exec_df["delay_days"].median()))) if not exec_df.empty else 2,
        "mkr_price": 1200,
        "participation_reference": {
            "mean": float(pd.to_numeric(polls_df["participation_rate"], errors="coerce").mean()),
            "std": float(pd.to_numeric(polls_df["participation_rate"], errors="coerce").std(ddof=0)),
        },
        "quorum_requirement": 0.12,
        "voting_type": "token_weighted",
    }

    # Write regenerated runtime universe files.
    write_csv("sim_agents.csv", agents_rows, ["agent_id", "role"])
    write_csv("sim_token_holders.csv", token_rows, ["agent_id", "balance", "delegate"])
    write_csv("sim_expertise.csv", expertise_rows, ["agent_id", "expertise_level", "score"])
    write_csv("sim_reputation.csv", reputation_rows, ["agent_id", "reputation_score"])
    write_csv("sim_delegation.csv", delegation_rows, ["delegator", "delegate", "amount"])
    write_csv("sim_social_network.csv", social_rows, ["agent_source", "agent_target", "weight"])
    write_csv("sim_voting_history.csv", voting_history_rows, ["proposal_id", "agent_id", "choice", "weight"])
    write_csv("sim_proposals.csv", proposals_rows, ["proposal_id", "type", "policy", "amount", "outcome", "quality", "support_ratio"])
    write_csv("sim_core_units.csv", core_rows, ["unit_id", "agent_id", "weight"])
    write_csv("sim_treasury.csv", treasury_rows, ["date", "balance", "inflow", "outflow"])
    with open(ROOT / "sim_governance_config.yaml", "w", encoding="utf-8") as fh:
        yaml.safe_dump(gov_cfg, fh, sort_keys=False, allow_unicode=False)
    log("  wrote sim_governance_config.yaml")
    log(
        f"  runtime universe rebuild complete: agents={len(agents_rows)}, "
        f"delegates={len(delegate_ids_sorted)}, voting_history={len(voting_history_rows)}"
    )


def write_csv(name: str, rows: List[Dict], columns: List[str]) -> None:
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=columns)
    else:
        for c in columns:
            if c not in df.columns:
                df[c] = ""
        df = df[columns]
    out = ROOT / name
    df.to_csv(out, index=False)
    log(f"  wrote {name}: rows={len(df)}")


def _write_mkr_holder_artifacts(
    mkr_balances_rows: List[Dict],
    mkr_distribution_summary: Dict,
) -> None:
    write_csv(
        "raw_makerdao_mkr_holder_balances.csv",
        mkr_balances_rows,
        ["address", "balance", "block", "timestamp"],
    )
    with open(ROOT / "raw_makerdao_mkr_distribution_summary.json", "w", encoding="utf-8") as fh:
        json.dump(mkr_distribution_summary, fh, indent=2)
    log("  wrote raw_makerdao_mkr_distribution_summary.json")


def run_refresh(fetch_mkr_holders: bool = True) -> None:
    mode = "FULL realworld refresh" if fetch_mkr_holders else "realworld refresh (reuse MKR holder artifacts)"
    log(f"Starting {mode} ...")

    delegates = fetch_all_delegates()
    delegate_addresses = {
        x.lower()
        for d in delegates
        for x in [str(d.get("address", "")), str(d.get("voteDelegateAddress", ""))]
        if x and x.lower() != "none"
    }
    log(f"Delegate address registry size: {len(delegate_addresses)}")

    exec_items = fetch_executive_items()
    polls = fetch_governance_polls(delegate_addresses)
    exec_rows = fetch_executive_votes(exec_items)
    signals = fetch_signal_requests(min_rows=MIN_ROWS["signals"])
    delegate_perf = build_delegate_performance(delegates)
    budget_rows, risk_rows, surplus_rows = build_budget_risk_surplus(exec_items)
    if fetch_mkr_holders:
        try:
            mkr_balances_rows, mkr_distribution_summary, latest_mkr_balances = fetch_mkr_holder_snapshots()
        except Exception as exc:
            log(f"  warning: MKR holder snapshot fetch failed ({exc})")
            log("  trying fallback to existing raw_makerdao_mkr_holder_balances.csv artifacts...")
            mkr_balances_rows, mkr_distribution_summary, latest_mkr_balances = _load_existing_mkr_holder_artifacts()
            if not latest_mkr_balances:
                raise RuntimeError(
                    "Unable to fetch MKR holder snapshots and no existing artifacts found. "
                    "Set COVALENT_API_KEY in environment and rerun."
                ) from exc
            log(
                f"  fallback loaded: rows={len(mkr_balances_rows)}, "
                f"latest_holder_count={len(latest_mkr_balances)}"
            )
    else:
        mkr_balances_rows, mkr_distribution_summary, latest_mkr_balances = _load_existing_mkr_holder_artifacts()
        if not latest_mkr_balances:
            raise RuntimeError(
                "No existing MKR holder artifacts found. Run with --only-mkr-fetch first."
            )
        log(
            "Reusing existing MKR holder artifacts "
            f"(rows={len(mkr_balances_rows)}, latest_holder_count={len(latest_mkr_balances)})"
        )

    write_csv(
        "raw_makerdao_governance_polls.csv",
        polls.rows,
        ["poll_id", "proposal_id", "support_ratio", "participation_rate", "delegate_support_ratio", "delegate_support_ratio_confidence"],
    )
    write_csv("raw_makerdao_executive_votes.csv", exec_rows.rows, ["exec_id", "proposal_id", "delay_days", "executed"])
    write_csv("raw_makerdao_signal_requests.csv", signals.rows, ["signal_id", "topic", "support_ratio", "status", "linked_proposal_id"])
    write_csv(
        "raw_makerdao_delegate_performance.csv",
        delegate_perf.rows,
        ["agent_id", "participation_rate", "missed_votes", "reputation_delta"],
    )
    write_csv("raw_makerdao_budget_transfers.csv", budget_rows.rows, ["proposal_id", "recipient_role", "amount_dai"])
    write_csv("raw_makerdao_risk_votes.csv", risk_rows.rows, ["vote_id", "proposal_id", "parameter", "old_value", "new_value", "result"])
    write_csv("raw_makerdao_surplus_buffer.csv", surplus_rows.rows, ["date", "buffer_dai"])
    _write_mkr_holder_artifacts(mkr_balances_rows, mkr_distribution_summary)

    rebuild_runtime_linked_files()
    rebuild_runtime_universe(delegates, latest_mkr_balances)

    log("Refresh complete.")
    log(
        "Summary windows: "
        f"polls={polls.days_window}d, executives={exec_rows.days_window}d, "
        f"signals={signals.days_window}d, budget/risk/surplus={budget_rows.days_window}d"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh MakerDAO realworld datasets.")
    parser.add_argument(
        "--skip-mkr-fetch",
        action="store_true",
        help="Skip MKR holder API fetch and reuse existing local holder artifacts.",
    )
    parser.add_argument(
        "--only-mkr-fetch",
        action="store_true",
        help="Only fetch MKR holder artifacts and exit (one-time heavy step).",
    )
    args = parser.parse_args()

    if args.skip_mkr_fetch and args.only_mkr_fetch:
        raise SystemExit("Choose only one mode: --skip-mkr-fetch OR --only-mkr-fetch.")

    if args.only_mkr_fetch:
        log("Starting one-time MKR holder fetch ...")
        rows, summary, _ = fetch_mkr_holder_snapshots()
        _write_mkr_holder_artifacts(rows, summary)
        log("MKR holder fetch complete.")
        return

    run_refresh(fetch_mkr_holders=not args.skip_mkr_fetch)


if __name__ == "__main__":
    main()

