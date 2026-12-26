"""Capture real desktop and mobile screenshots using a temporary offline workspace."""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--mode", choices=["offline", "gemini"], default="offline")
args = parser.parse_args()
with socket.socket() as reservation:
    reservation.bind(("127.0.0.1", 0))
    port = reservation.getsockname()[1]
with tempfile.TemporaryDirectory() as temp:
    env = dict(os.environ,TUTOR_MODE=args.mode,TUTOR_DATA_DIR=temp,CODEFORGE_PUBLIC_ACCESS="false")
    process = subprocess.Popen([sys.executable,"-m","streamlit","run",str(root/"streamlit_app.py"),"--server.headless=true",f"--server.port={port}","--browser.gatherUsageStats=false"],cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Screenshot server exited before startup.")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1",port)) == 0:
                    break
            time.sleep(.2)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge",headless=True)
            page = browser.new_page(viewport={"width":1440,"height":1080},device_scale_factor=1)
            page.goto(f"http://127.0.0.1:{port}")
            page.get_by_role("heading",name="CodeForge-AI",exact=True).wait_for(timeout=60000)
            page.screenshot(path=str(root/"docs/workspace-empty.png"),full_page=True)
            page.locator('input[type="file"]').set_input_files(str(root/"samples/programming_notes.pdf"))
            page.get_by_role("button",name="[>] Index document",exact=True).click()
            page.get_by_text("Document indexed.",exact=True).wait_for(timeout=60000)
            page.get_by_placeholder("> Ask your notes...").fill("What is binary search?")
            page.get_by_placeholder("> Ask your notes...").press("Enter")
            page.get_by_text("[+] SOURCES /",exact=False).first.click(timeout=60000)
            page.get_by_text("programming_notes.pdf",exact=False).first.wait_for()
            page.wait_for_timeout(700)
            page.get_by_text("WORKSPACE / DOCUMENT INTELLIGENCE", exact=False).first.scroll_into_view_if_needed()
            page.screenshot(path=str(root/"docs/workspace-desktop.png"),full_page=True)
            page.set_viewport_size({"width":390,"height":844})
            page.wait_for_timeout(500)
            page.screenshot(path=str(root/"docs/workspace-mobile.png"),full_page=True)
            browser.close()
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True)
        else:
            process.terminate()
        process.wait(timeout=20)
