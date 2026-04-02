from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import TimeoutException, ElementClickInterceptedException
import os
import time

# Streamlit app URL from environment variable (or default)
STREAMLIT_URL = os.environ.get("STREAMLIT_APP_URL", "https://joeldev.streamlit.app/")

def find_wakeup_button(driver, wait):
    """
    Try to find the wake-up button in the current document context.
    Returns the element if found, otherwise None.
    """
    try:
        return wait.until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "button[data-testid='wakeup-button-owner']"))
        )
    except TimeoutException:
        return None

def click_button(driver, button):
    """
    Try normal click first, then fall back to JavaScript click.
    """
    try:
        button.click()
    except ElementClickInterceptedException:
        driver.execute_script("arguments[0].click();", button)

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

        wait = WebDriverWait(driver, 30)

        # Wait until page is fully loaded
        wait.until(lambda d: d.execute_script("return document.readyState") == "complete")

        try:
            # Look for the wake-up button
            button = find_wakeup_button(driver, wait)

            # If not found in main document, check inside iframes
            if button is None:
                iframes = driver.find_elements(By.TAG_NAME, "iframe")
                print(f"Wake-up button not found in main document. Checking {len(iframes)} iframe(s)...")

                for i, iframe in enumerate(iframes):
                    driver.switch_to.default_content()
                    driver.switch_to.frame(iframe)
                    print(f"Checking iframe {i + 1}/{len(iframes)}...")
                    button = find_wakeup_button(driver, wait)
                    if button is not None:
                        break

            if button is not None:
                print("Wake-up button found. Clicking...")

                # Scroll button into view before clicking
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", button)
                time.sleep(1)

                # Wait until button is clickable if possible
                try:
                    wait.until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, "button[data-testid='wakeup-button-owner']"))
                    )
                except TimeoutException:
                    print("Button found but not reported clickable yet. Attempting click anyway...")

                click_button(driver, button)

                # After clicking, check if it disappears
                try:
                    wait.until(
                        EC.invisibility_of_element_located((By.CSS_SELECTOR, "button[data-testid='wakeup-button-owner']"))
                    )
                    print("Button clicked and disappeared ✅ (app should be waking up)")
                except TimeoutException:
                    print("Button was clicked but did NOT disappear ❌ (possible failure)")
                    driver.save_screenshot("wake_button_not_disappeared.png")
                    exit(1)

            else:
                # No button at all → app is assumed to be awake
                print("No wake-up button found. Assuming app is already awake ✅")

        except TimeoutException:
            # No button at all → app is assumed to be awake
            print("No wake-up button found. Assuming app is already awake ✅")

    except Exception as e:
        print(f"Unexpected error: {e}")
        driver.save_screenshot("unexpected_error.png")
        exit(1)
    finally:
        driver.quit()
        print("Script finished.")

if __name__ == "__main__":
    main()
