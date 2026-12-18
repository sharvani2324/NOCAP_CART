"""Store Policy Loader & Grounded Section Retriever for NOCAP CART."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


class PolicyIndex:
    """Loads official Saffron Retail Group policy sections (1.1..8.1) without modification."""

    def __init__(self, records: List[Dict[str, Any]], source_name: str):
        self.source_name = source_name
        self.records = records
        self.by_id: Dict[str, Dict[str, Any]] = {r["section_id"]: r for r in records}
        self.subsections: List[Dict[str, Any]] = [r for r in records if "." in r["section_id"]]
        self.valid_section_ids: Set[str] = set(self.by_id.keys())

        # Extract exact rupee amounts mentioned in policy.md (e.g. 499, 49, 10000)
        self.policy_amounts: Set[float] = set()
        for r in records:
            for m in re.finditer(r"₹\s?([0-9][0-9,]*)", r["content"]):
                self.policy_amounts.add(float(m.group(1).replace(",", "")))

    @classmethod
    def from_markdown(cls, policy_path: Path) -> "PolicyIndex":
        text = policy_path.read_text(encoding="utf-8")
        lines = text.splitlines()
        records: List[Dict[str, Any]] = []
        cur_sec_id: Optional[str] = None
        cur_sec_name: Optional[str] = None
        cur_sub_id: Optional[str] = None
        cur_sub_name: Optional[str] = None
        sec_buf: List[str] = []
        sub_buf: List[str] = []

        def flush_sub() -> None:
            nonlocal sub_buf
            if cur_sub_id is not None:
                records.append(
                    {
                        "section_id": cur_sub_id,
                        "parent_section_id": cur_sec_id,
                        "section_name": cur_sec_name or "",
                        "subsection_name": cur_sub_name,
                        "content": "\n".join(sub_buf).strip(),
                        "source_reference": "data/policy.md",
                    }
                )
                sub_buf = []

        def flush_sec() -> None:
            nonlocal sec_buf
            if cur_sec_id is not None:
                records.append(
                    {
                        "section_id": cur_sec_id,
                        "parent_section_id": None,
                        "section_name": cur_sec_name or "",
                        "subsection_name": None,
                        "content": "\n".join(sec_buf).strip(),
                        "source_reference": "data/policy.md",
                    }
                )
                sec_buf = []

        for line in lines:
            m_sec = re.match(r"^##\s+(\d+)\.\s+(.+?)\s*$", line)
            m_sub = re.match(r"^###\s+(\d+\.\d+)\s+(.+?)\s*$", line)
            if m_sec:
                flush_sub()
                flush_sec()
                cur_sec_id = m_sec.group(1)
                cur_sec_name = m_sec.group(2)
                cur_sub_id = None
                cur_sub_name = None
                sec_buf = [line]
            elif m_sub:
                flush_sub()
                cur_sub_id = m_sub.group(1)
                cur_sub_name = m_sub.group(2)
                sub_buf = []
                sec_buf.append(line)
            else:
                if cur_sec_id is not None:
                    sec_buf.append(line)
                if cur_sub_id is not None:
                    sub_buf.append(line)

        flush_sub()
        flush_sec()
        return cls(records, source_name=f"md:{policy_path}")

    @classmethod
    def from_db_rows(cls, rows: List[Dict[str, Any]]) -> "PolicyIndex":
        return cls(rows, source_name="supabase:policy_sections")

    def get_sections(self, section_ids: List[str]) -> List[Dict[str, Any]]:
        out = []
        for sid in section_ids:
            if sid in self.by_id:
                out.append(self.by_id[sid])
        return out
