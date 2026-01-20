import time
import json
import os
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from groq import Groq 

# ================= USER CONFIGURATION =================

FORM_URL = "https://forms.gle/SxJaugMxvnVVB1aU9" 
GROQ_API_KEY = "GROQ API KEY" # <--- PASTE KEY HERE

USER_CONFIG = {
    "FULL_NAME": "NAME",         
    "COLLEGE_NAME": "KLE Tech University, BVB Campus, Hubli", #collage name and you can add additional details to be added in the form
}

# ================= SETUP =================
if "PASTE_YOUR" in GROQ_API_KEY or not GROQ_API_KEY:
    raise ValueError("❌ PASTE YOUR GROQ KEY IN LINE 15")

client = Groq(api_key=GROQ_API_KEY)

def get_ai_answer(question, options):
    prompt = f"""
    You are an expert exam solver for NCC.
    
    Question: "{question}"
    Options: {json.dumps(options)}
    
    INSTRUCTIONS:
    1. Select the single most accurate option.
    2. Output ONLY the exact text of that option. 
    3. Do NOT explain. Do NOT output "<think>" tags.
    """
    try:
        completion = client.chat.completions.create(
            # Switch back to Llama-3.3-70b as it is safer/stricter than DeepSeek for this specific script structure
            model="llama-3.3-70b-versatile", 
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1
        )
        
        raw_answer = completion.choices[0].message.content.strip()
        
        # --- CLEANING LOGIC ---
        # 1. Remove <think>...</think> blocks (Common in DeepSeek/Reasoning models)
        clean_answer = re.sub(r'<think>.*?</think>', '', raw_answer, flags=re.DOTALL).strip()
        
        # 2. Remove quotes if AI added them
        clean_answer = clean_answer.replace('"', '').replace("'", "")
        
        # 3. Remove leading labels like "Answer:" or "Option:"
        clean_answer = re.sub(r'^(Answer:|Option:|The answer is)\s*', '', clean_answer, flags=re.IGNORECASE).strip()

        print(f"      🧠 AI Raw: {raw_answer[:20]}... -> Clean: {clean_answer[:20]}...")
        return clean_answer
    except Exception as e:
        print(f"      ⚠ AI Error: {e}")
        return None

def scroll_to(driver, element):
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        time.sleep(0.05)
    except:
        pass

def is_selected(element):
    return element.get_attribute("aria-checked") == "true"

def fill_text_input(driver, container, value):
    try:
        inputs = container.find_elements(By.CSS_SELECTOR, "input.whsOnd, textarea")
        for inp in inputs:
            if inp.is_displayed():
                inp.clear()
                inp.send_keys(value)
                inp.send_keys(Keys.TAB)
                driver.find_element(By.TAG_NAME, "body").click()
                return True
    except:
        return False

# ================= MAIN LOGIC =================

def main():
    os.environ['WDM_CACHE_PATH'] = 'drivers' 
    options = webdriver.ChromeOptions()
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
    except:
        driver = webdriver.Chrome(options=options)

    print(f"🚀 Opening Form...")
    driver.get(FORM_URL)
    time.sleep(3)

    last_question_count = 0
    stuck_counter = 0

    while True:
        # 1. FIND ALL BLOCKS (Use Count as Page ID)
        questions = driver.find_elements(By.CSS_SELECTOR, "div[role='listitem']")
        current_count = len(questions)

        # 2. DETECT PAGE CHANGE
        if current_count != last_question_count:
            print(f"\n📄 NEW PAGE DETECTED (Blocks: {current_count})")
            stuck_counter = 0 # RESET COUNTER
            last_question_count = current_count
        else:
            # Same page?
            pass

        # 3. SCAN & ANSWER
        # We process EVERY block every time. No skipping.
        for block in questions:
            try:
                # Get Title
                try:
                    title_el = block.find_element(By.CSS_SELECTOR, "div[role='heading']")
                    q_text = title_el.text.lower().strip()
                except:
                    continue

                # A. Personal Info
                if 'college' not in q_text and any(k in q_text for k in ['name', 'cadet', 'candidate']):
                    fill_text_input(driver, block, USER_CONFIG["FULL_NAME"])
                    continue
                if 'email' in q_text:
                    fill_text_input(driver, block, USER_CONFIG["EMAIL"])
                    continue
                if any(k in q_text for k in ['usn', 'roll', 'regiment']):
                    fill_text_input(driver, block, USER_CONFIG["USN"])
                    continue

                # B. Dropdowns
                dropdowns = block.find_elements(By.CSS_SELECTOR, "div[role='listbox']")
                if dropdowns:
                    if not dropdowns[0].get_attribute("aria-activedescendant"):
                        scroll_to(driver, dropdowns[0])
                        dropdowns[0].click()
                        time.sleep(1)
                        opts = driver.find_elements(By.CSS_SELECTOR, "div[role='option']")
                        for opt in opts:
                            if USER_CONFIG["COLLEGE_NAME"].lower() in opt.text.lower():
                                opt.click()
                                time.sleep(0.5)
                                break
                    continue

                # C. MCQs
                options_els = block.find_elements(By.CSS_SELECTOR, "div[role='radio'], div[role='checkbox']")
                if not options_els: continue

                # CRITICAL: If already answered, SKIP IT.
                # But if we are "Stuck" (counter > 1), we re-check everything.
                if stuck_counter < 2:
                    if any(is_selected(opt) for opt in options_els):
                        continue 

                scroll_to(driver, block)
                
                # Double check selection after scroll
                if any(is_selected(opt) for opt in options_els):
                    continue

                # Extract Options
                options_map = {}
                options_text_list = []
                for opt in options_els:
                    txt = opt.get_attribute("aria-label") or opt.text
                    if not txt:
                        try: txt = opt.find_element(By.XPATH, ".//span").text
                        except: pass
                    if txt:
                        options_text_list.append(txt)
                        options_map[txt] = opt

                if not options_text_list: continue

                print(f"   🤖 Filling: {q_text[:30]}...")
                answer = get_ai_answer(q_text, options_text_list)
                
                # CLICK LOGIC
                btn_to_click = None
                if answer and answer in options_map:
                    btn_to_click = options_map[answer]
                elif answer:
                     for key, btn in options_map.items():
                        if answer.lower() in key.lower() or key.lower() in answer.lower():
                            btn_to_click = btn
                            break
                
                # FALLBACK: Option 1
                if not btn_to_click:
                    print(f"      ⚠ Mismatch. Forcing Option 1.")
                    btn_to_click = options_els[0] 
                
                if btn_to_click:
                    driver.execute_script("arguments[0].click();", btn_to_click)
                    time.sleep(0.05) 

            except Exception:
                pass

        # --- NAVIGATION ---
        if driver.find_elements(By.XPATH, "//span[contains(text(), 'Submit')]"):
            print("\n🛑 SUBMIT BUTTON FOUND. SCRIPT PAUSED.")
            print("🛑 Please review and submit manually.")
            break

        next_btns = driver.find_elements(By.XPATH, "//span[contains(text(), 'Next')]")
        if next_btns:
            print("➡ Clicking Next...")
            # Mark that we attempted a move
            stuck_counter += 1
            
            try:
                scroll_to(driver, next_btns[0])
                next_btns[0].click()
            except:
                driver.execute_script("arguments[0].click();", next_btns[0])
            
            # WAIT for page transition
            time.sleep(5)
        else:
            print("❓ No navigation found. Retrying...")
            time.sleep(3)

    print("✅ Finished. Press Enter to close.")
    input()
    driver.quit()

if __name__ == "__main__":
    main()
