"""Opens the contact page in a real browser, fills in the form and sends it once."""
import re

from playwright.sync_api import Error, sync_playwright

CAPTCHA = ("iframe[src*='recaptcha'], iframe[src*='hcaptcha'], iframe[src*='challenges.cloudflare.com'], "
           ".g-recaptcha, .h-captcha, .cf-turnstile, script[src*='recaptcha/api.js?render=']")
SUCCESS = re.compile(r"thank|message (has been |was )?(sent|received)|successfully|get back to you|be in touch", re.IGNORECASE)
FAILURE = re.compile(r"\b(error|sorry|went wrong|failed|could not|try again|not (been )?sent)\b", re.IGNORECASE)


def run(settings, visitor, token, evidence, screenshot=None):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            visit(page, settings, visitor, token, evidence)
            if screenshot:
                page.screenshot(path=screenshot, full_page=True)
        finally:
            browser.close()


def visit(page, settings, visitor, token, e):
    page.on("pageerror", lambda error: e.script_errors.append(str(error).splitlines()[0]))
    try:
        response = page.goto(settings["url"], timeout=30_000)
        e.page_status = response.status if response else None
        page.wait_for_load_state("networkidle", timeout=10_000)
    except Error as error:
        if e.page_status is None:
            e.page_error = error.message.splitlines()[0]
            return
        # A page that keeps loading in the background is still usable.
    if e.page_status >= 400:
        return

    form = find_form(page, settings.get("form"))
    if not form:
        return
    e.form_found = True
    if any(f.locator(CAPTCHA).count() for f in page.frames):
        e.captcha = True
        return

    fill(form, visitor, token, settings.get("fields", {}))
    before = visible_text(page)
    sent = []
    # The request that carries our token is the form being sent; trackers and chat widgets are not.
    page.on("request", lambda r: sent.append(r) if token in r.url or token in body(r) else None)
    button = form.locator("button[type=submit], input[type=submit], button:not([type])")
    if not button.count():
        button = form.locator("button, input[type=button], [role=button]")
    if button.count():
        button.last.click()
    else:
        form.locator("input").first.press("Enter")

    for _ in range(100):  # up to 10 s for the browser to send, a further 20 s for the answer
        if sent:
            break
        page.wait_for_timeout(100)
    if not sent:
        e.invalid_fields = form.evaluate("f => f.checkValidity ? [...f.querySelectorAll(':invalid')].map(x => x.name || x.id) : []")
        return
    e.submitted = True
    e.submit_status = answer(page, sent[0])
    new_text = ""
    for _ in range(20):
        page.wait_for_timeout(250)
        new_text = "\n".join(x for x in visible_text(page) if x not in before)
        if new_text:
            break
    wanted = settings.get("success_text")
    if wanted:
        e.page_says = "success" if wanted.lower() in new_text.lower() else "error"
    elif FAILURE.search(new_text):
        e.page_says = "error"
    elif SUCCESS.search(new_text):
        e.page_says = "success"


def body(request):
    try:
        return (request.post_data_buffer or b"").decode(errors="replace")
    except Error:
        return ""


def answer(page, request):
    for _ in range(200):
        if request.failure:
            return None
        response = request.response() if request.timing["responseStart"] >= 0 else None
        if response:
            return response.status
        page.wait_for_timeout(100)
    return None


def find_form(page, selector):
    """The contact form is the one with a message box; it may sit inside an iframe."""
    best = (0, None)
    for frame in page.frames:
        forms = frame.locator(selector or "form")
        for i in range(forms.count()):
            form = forms.nth(i)
            score = 2 * form.locator("textarea").count() + form.locator("input[type=email], input[name*=mail i]").count()
            if selector:
                score += 1
            if score > best[0]:
                best = (score, form)
    return best[1]


def fill(form, visitor, token, fields):
    message = f"Automatic test of this contact form. Nothing to do. Reference {token}"
    controls = form.locator("input, textarea, select")
    chosen = set()
    for i in range(controls.count()):
        control = controls.nth(i)
        tag = control.evaluate("x => x.tagName.toLowerCase()")
        kind = (control.get_attribute("type") or "text").lower()
        name = control.get_attribute("name") or control.get_attribute("id") or ""
        if name in fields:
            value = str(fields[name]).replace("{token}", token)
            control.select_option(value) if tag == "select" else control.fill(value)
        # Hidden fields are often traps for robots: a person would leave them empty.
        elif kind in ("hidden", "submit", "button", "image", "reset", "file") or not control.is_visible():
            continue
        elif tag == "textarea":
            control.fill(message)
        elif tag == "select":
            values = control.evaluate("x => [...x.options].filter(o => o.value && !o.disabled).map(o => o.value)")
            if values:
                control.select_option(values[0])
        elif kind == "checkbox":
            if control.get_attribute("required") is not None:
                control.check()
        elif kind == "radio":
            if name not in chosen:
                chosen.add(name)
                control.check()
        else:
            control.fill(guess(kind, name.lower(), visitor))


def guess(kind, name, visitor):
    if kind == "email" or "mail" in name:
        return visitor
    if kind == "tel" or "phone" in name or "tel" in name:
        return "+12025550123"  # reserved for fiction
    if kind == "url" or "website" in name:
        return "https://example.com"
    if kind == "number":
        return "1"
    if kind == "date":
        return "2030-01-15"
    if "subject" in name:
        return "Contact form test"
    return "Fake Customer"


def visible_text(page):
    lines = []
    for frame in page.frames:
        try:
            lines += [x.strip() for x in frame.locator("body").inner_text(timeout=2_000).splitlines() if x.strip()]
        except Error:
            pass  # the frame is being replaced
    return lines
