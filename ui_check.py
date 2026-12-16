import os
from playwright.sync_api import sync_playwright
import shutil, sys

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROMIUM"), args=["--no-sandbox"])
    for w in [390, 1440]:
        tab = b.new_page(viewport={"width": w, "height": 850})
        errors = []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.goto(sys.argv[1])
        tab.wait_for_selector("details", timeout=8000)
        tab.locator("summary").first.click()
        assert tab.locator("article a").first.get_attribute("href").startswith("http")
        for i in range(11):
            tab.locator("nav button").nth(i).click()
            assert tab.locator("#content").inner_text().strip()
            assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth"), (
                i,
                w,
            )
            if i == 1:
                tab.locator("input").fill("tsmc")
                assert tab.locator("details").count()
        assert not errors, errors
        print(w, "ok")
    b.close()
