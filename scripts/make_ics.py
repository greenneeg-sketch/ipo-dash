"""공모주 일정을 아이폰 캘린더 구독용 calendar.ics 로 만든다.

- 청약: 시작일~마감일 종일 일정, 마감일 오후 3시 알람(비례 넣을 시간)
- 환불일: 종일 일정
- 상장일: 08:55~09:05 일정, 정각 알람 = 8시 55분에 울림
"""
import os
from datetime import date, timedelta

from common import ROOT, load


def esc(s):
    return str(s).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", "\\n")


def d8(s):
    return s.replace("-", "")


def next_day(s):
    y, m, d = map(int, s.split("-"))
    return (date(y, m, d) + timedelta(days=1)).isoformat()


def event(uid, summary, start, end, allday, desc="", alarm=None):
    lines = ["BEGIN:VEVENT", f"UID:{uid}@ipo-dash", f"SUMMARY:{esc(summary)}"]
    if allday:
        lines += [f"DTSTART;VALUE=DATE:{d8(start)}", f"DTEND;VALUE=DATE:{d8(end)}"]
    else:
        lines += [f"DTSTART;TZID=Asia/Seoul:{start}", f"DTEND;TZID=Asia/Seoul:{end}"]
    if desc:
        lines.append(f"DESCRIPTION:{esc(desc)}")
    if alarm:
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{esc(summary)}", f"TRIGGER{alarm}", "END:VALARM"]
    lines.append("END:VEVENT")
    return lines


def build(items, grades=None):
    grades = grades or {}
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//ipo-dash//KO", "CALSCALE:GREGORIAN",
           "X-WR-CALNAME:공모주 일정", "X-WR-TIMEZONE:Asia/Seoul"]
    for i in items:
        g = grades.get(i["id"], "")
        tag = f"[{g}] " if g else ""
        uw = ", ".join(i.get("underwriters", []))
        if i.get("subStart") and i.get("subEnd"):
            # 마감일 15시 알람: 종일 일정 시작(0시) 기준 +(일수*24+15)시간
            days = (date.fromisoformat(i["subEnd"]) - date.fromisoformat(i["subStart"])).days
            out += event(f"{i['id']}-sub", f"{tag}청약 {i['name']}", i["subStart"], next_day(i["subEnd"]), True,
                         f"주관: {uw}", alarm=f":PT{days * 24 + 15}H")
        if i.get("refund"):
            out += event(f"{i['id']}-ref", f"환불 {i['name']}", i["refund"], next_day(i["refund"]), True)
        if i.get("listDate"):
            ld = d8(i["listDate"])
            out += event(f"{i['id']}-list", f"상장 {i['name']} 9시~9시5분 매도", f"{ld}T085500", f"{ld}T090500",
                         False, "책 기준: 9시~9시 5분 근처 시장가 매도", alarm=":PT0M")
    out.append("END:VCALENDAR")
    return "\r\n".join(out) + "\r\n"


if __name__ == "__main__":
    items = load("ipos.json", {"items": []})["items"]
    grades = load("grades.json", {})
    with open(os.path.join(ROOT, "calendar.ics"), "w", encoding="utf-8") as f:
        f.write(build(items, grades))
    print("calendar.ics 생성")
