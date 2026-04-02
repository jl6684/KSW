from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException, StaleElementReferenceException
import os
import time

# Streamlit app URL from environment variable (or default)
STREAMLIT_URL = os.environ.get("STREAMLIT_APP_URL", "https://joeldev.streamlit.app/")

# Sleep-screen text fragments commonly shown by Streamlit
SLEEP_TEXT_SNIPPETS = [
    "gone to sleep due to inactivity",
    "wake it back up",
    "get this app back up",
    "your app is in the oven",
    "waking up",
]

def switch_to_default(driver):
    try:
        driver.switch_to.default_content()
    except Exception:
        pass

def find_element_recursive(driver, by, value, max_depth=5, depth=0):
    """
    Search current document and nested iframes recursively.
    Leaves driver focused on the frame where the element is found.
    """
    try:
        elements = driver.find_elements(by, value)
        if elements:
            return elements[0]
    except Exception:
        pass

    if depth >= max_depth:
        return None

    try:
        frames = driver.find_elements(By.TAG_NAME, "iframe")
    except Exception:
        frames = []

    for frame in frames:
        try:
            driver.switch_to.frame(frame)
            found = find_element_recursive(driver, by, value, max_depth=max_depth, depth=depth + 1)
            if found is not None:
                return found
            driver.switch_to.parent_frame()
        except Exception:
            try:
                driver.switch_to.parent_frame()
            except Exception:
                switch_to_default(driver)

    return None

def page_contains_sleep_text(driver, max_depth=5, depth=0):
    """
    Check current document and nested iframes for Streamlit sleep-screen text.
    Leaves driver focused on the frame where the text is found.
    """
    try:
        body_text = driver.find_element(By.TAG_NAME, "body").text.lower()
        if any(snippet in body_text for snippet in SLEEP_TEXT_SNIPPETS):
            return True
    except Exception:
        pass

    if depth >= max_depth:
        return False

    try:
        frames = driver.find_elements(By.TAG_NAME, "iframe")
    except Exception:
        frames = []

    for frame in frames:
        try:
            driver.switch_to.frame(frame)
            if page_contains_sleep_text(driver, max_depth=max_depth, depth=depth + 1):
                return True
            driver.switch_to.parent_frame()
        except Exception:
            try:
                driver.switch_to.parent_frame()
            except Exception:
                switch_to_default(driver)

    return False

def find_wakeup_button(driver):
    """
    Try to find the wake-up button in the current document context or nested iframes.
    Returns the element if found, otherwise None.
    """
    selectors = [
        (By.CSS_SELECTOR, "button[data-testid='wakeup-button-owner']"),
        (By.CSS_SELECTOR, "button[data-testid^='wakeup-button']"),
        (By.XPATH, "//button[contains(., 'get this app back up')]"),
        (By.XPATH, "//button[contains(., 'wake it back up')]"),
    ]

    switch_to_default(driver)

    for by, value in selectors:
        found = find_element_recursive(driver, by, value)
        if found is not None:
            return found

        switch_to_default(driver)

    return None

def click_button(driver, button):
    """
    Try normal click first, then fall back to JavaScript click.
    """
    try:
        button.click()
        return
    except (ElementClickInterceptedException, StaleElementReferenceException):
        pass
    except Exception:
        pass

    try:
        driver.execute_script("arguments[0].click();", button)
        return
    except Exception:
        pass

    # Final fallback: re-find by generic selector in current context and JS click again
    try:
        retry = driver.find_element(By.CSS_SELECTOR, "button[data-testid^='wakeup-button']")
        driver.execute_script("arguments[0].click();", retry)
    except Exception as e:
        raise RuntimeError(f"Failed to click wake-up button: {e}")

def wait_until_sleep_screen_disappears(driver, timeout=90, poll=2):
    """
    After clicking wake-up, wait for sleep UI/text to disappear.
    """
    end = time.time() + timeout

    while time.time() < end:
        switch_to_default(driver)

        # If button is gone and sleep text is gone, treat as success
        button = find_wakeup_button(driver)

        switch_to_default(driver)
        sleep_text_present = page_contains_sleep_text(driver)

        if button is None and not sleep_text_present:
            return True

        time.sleep(poll)

    return False

def main():
    options = Options()
    options.add_argument('--headless=new')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--window-size=1920,1080')

    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)

    try:
        driver.get(STREAMLIT_URL)
        print(f"Opened {STREAMLIT_URL}")

        wait = WebDriverWait(driver, 45)

        # Wait until page is fully loaded
        wait.until(lambda d: d.execute_script("return document.readyState") == "complete")

        # Try a few rounds because the Streamlit shell and iframe can load in stages
        for attempt in range(1, 4):
            print(f"Attempt {attempt}/3")

            # Look for the wake-up button
            found_button = None
            deadline = time.time() + 45

            while time.time() < deadline:
                switch_to_default(driver)
                found_button = find_wakeup_button(driver)
                if found_button is not None:
                    break
                time.sleep(2)

            if found_button is not None:
                print("Wake-up button found. Clicking...")

                # Scroll button into view before clicking
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", found_button)
                time.sleep(1)

                click_button(driver, found_button)

                # After clicking, check if it disappears
                if wait_until_sleep_screen_disappears(driver, timeout=120, poll=2):
                    print("Button clicked and sleep screen disappeared ✅ (app should be waking up)")
                    return
                else:
                    print("Button was clicked but sleep screen did NOT disappear ❌ (possible failure)")
                    driver.save_screenshot("wake_button_not_disappeared.png")

            switch_to_default(driver)
            sleeping = page_contains_sleep_text(driver)

            if sleeping:
                print("Sleep screen detected, but no clickable wake-up button was found yet.")
            else:
                # No sleep text and no button at all → app is assumed to be awake
                print("No sleep screen text found and no wake-up button found. Assuming app is already awake ✅")
                return

            # Refresh and retry if still sleeping
            print("Refreshing and retrying...")
            switch_to_default(driver)
            driver.refresh()
            wait.until(lambda d: d.execute_script("return document.readyState") == "complete")
            time.sleep(3)

        # If we got here, all retries failed
        driver.save_screenshot("final_failure.png")
        print("App still appears to be sleeping after retries ❌")
        raise SystemExit(1)

    except Exception as e:
        print(f"Unexpected error: {e}")
        try:
            driver.save_screenshot("unexpected_error.png")
        except Exception:
            pass
        raise SystemExit(1)
    finally:
        driver.quit()
        print("Script finished.")

if __name__ == "__main__":
    main()
