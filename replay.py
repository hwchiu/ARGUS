"""Window audit of a captured RSS snapshot. No assumptions about arrival time."""

import sys, xml.etree.ElementTree as ET
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from collections import Counter


def audit(path, start):
    dates = Counter(
        parsedate_to_datetime(n.text).date()
        for n in ET.parse(path).findall(".//item/pubDate")
        if n.text
    )
    return {
        str(start + timedelta(days=i)): dates[start + timedelta(days=i)]
        for i in range(30)
    }


if __name__ == "__main__":
    d = audit(sys.argv[1], date.fromisoformat(sys.argv[2]))
    print(d, sum(d.values()), sum(bool(i) for i in d.values()))
