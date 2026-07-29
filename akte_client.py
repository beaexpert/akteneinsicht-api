"""
    beA.expert AKTENEINSICHT CLIENT / EXPERIMENTAL
    ---------------------------------
    Demo script not intented for production
    Version 1.2 / 29.07.2026
    (c) be next GmbH (Licence: GPL-2.0 & BSD-3-Clause)
    https://opensource.org/licenses/GPL-2.0
    https://opensource.org/licenses/BSD-3-Clause

    notice: to use this script you first need to
            subscribe to the beA.expert API 
            more info: https://bea.expert/api/

    1.0: initial version
    1.1: Added pagination for overview to retrieve all documents, added support 
         for downloading both ZIP and PDF files for all available documents.
    1.2: Added 2-step login procedure and configuration toggle.
"""
import requests
import base64
import json
import sys
import os
import configparser
import urllib.parse

# =========================================================================
# CONFIGURATION
# =========================================================================
__current_path = os.path.dirname(os.path.abspath(__file__)) #os.getcwd()
__config_file=__current_path+'/private.config.ini'
if os.path.exists(__config_file):
    __config = configparser.ConfigParser()
    __config.read(__config_file)    
else :
    __config = {
        "BEA_EXPERT_API": {
            "HOST": "...",
            "BEX_IDENT": "..."
        },
        "SOFTWARETOKEN":{
            "B64":"....",
            "FILE":"....",
            "PWD":"....",
            "SCHULUNG":False,
            "USE_2_STEP_LOGIN":False # Set to False to use the legacy server-side signature login
        },
    }

# Safe config retriever to handle both ConfigParser and Dictionary formats
def get_config_bool(section, key, default=False):
    if isinstance(__config, configparser.ConfigParser):
        return __config.getboolean(section, key, fallback=default)
    return __config.get(section, {}).get(key, default)

# =========================================================================
# API REQUEST WRAPPER & HELPERS
# =========================================================================
def send_request(__req, __func):
    """
    Sends the url-encoded base64 JSON payload to the server.
    __req: dictionary containing the payload parameters
    __func: string containing the endpoint path (e.g., '/bex_akt_login')
    """
    url = __config["BEA_EXPERT_API"]["HOST"] + __func
    
    # Convert dict to JSON string, then encode to base64
    json_str = json.dumps(__req)
    req_b64 = base64.b64encode(json_str.encode('utf-8'))
    data = 'j=' + str(req_b64, "utf-8")
    
    headers = {
        'Content-type': 'application/x-www-form-urlencoded', 
        'bex-ident': __config["BEA_EXPERT_API"]["BEX_IDENT"]
    }    
    
    try:
        r = requests.post(url, data=data, headers=headers)
        # Parse the JSON answer from the server
        return r.json()
    except Exception as e:
        print(f"HTTP Connection Error: {str(e)}")
        sys.exit(1)

def check_error(response, step_name):
    """Checks if the server returned an error key and aborts if true."""
    if "error" in response:
        print(f"Error during {step_name}: {response['error']}")
        sys.exit(1)

def download_and_save_file(token, file_url, expected_ext, fallback_aktenzeichen):
    """Helper to download and save files (ZIP or PDF), ensuring proper naming.
       Skips download if the file already exists."""
    
    # Predict filename first to check if it exists locally
    url_path = urllib.parse.urlparse(file_url).path
    raw_basename = urllib.parse.unquote(os.path.basename(url_path))
    
    # Strip strictly invalid OS filename characters
    invalid_chars = '<>:"/\\|?*'
    clean_basename = ''.join(c for c in raw_basename if c not in invalid_chars)
    
    # Fallback naming if the filename is empty or unhelpful
    if not clean_basename or clean_basename.lower().startswith("aktenuebersicht"):
        safe_aktenzeichen = fallback_aktenzeichen.replace("/", "_").replace(" ", "_")
        filename = f"Akte_{safe_aktenzeichen}{expected_ext}" 
    else:
        # Ensure the filename ends with the correct extension
        filename = clean_basename if clean_basename.lower().endswith(expected_ext) else f"{clean_basename}{expected_ext}"

    filepath = os.path.join(__current_path, filename)
    
    # Only download if the file does not already exist
    if os.path.exists(filepath):
        print(f"    -> File '{filename}' already exists locally. Skipping download.")
        return token # Return unmodified token as no API call was made

    # Proceed with download
    download_payload = {
        "token": token,
        "url": file_url
    }
    
    download_res = send_request(download_payload, "/bex_akt_download_file")
    check_error(download_res, f"File download ({expected_ext})")

    new_token = download_res.get("token")
    b64_payload = download_res.get("payload")
    
    if b64_payload:
        file_data = base64.b64decode(b64_payload)
        with open(filepath, "wb") as f:
            f.write(file_data)
            
        print(f"    -> Successfully downloaded and saved '{filename}' ({len(file_data)} bytes)")
    else:
        print(f"    -> Server returned success for {expected_ext} but payload was empty.")
        
    return new_token

# =========================================================================
# MAIN 
# =========================================================================
def main():
    print("Starting Akteneinsicht Client ...")

    if __config["SOFTWARETOKEN"].get("B64", "") == "":
        if not os.path.exists(__config["SOFTWARETOKEN"]["FILE"]):
            print(f"File not found: {__config['SOFTWARETOKEN']['FILE']}")
            sys.exit(1)
            
        with open(__config["SOFTWARETOKEN"]["FILE"], "rb") as f:
            token_b64 = base64.b64encode(f.read()).decode('ascii')
    else:
        token_b64 = __config["SOFTWARETOKEN"]["B64"]

    if token_b64 == "":
        print(f"Error: Token is empty!")
        sys.exit(1)

    # Configuration toggles
    is_schulung = get_config_bool('SOFTWARETOKEN', 'SCHULUNG', False)
    use_2_step = get_config_bool('SOFTWARETOKEN', 'USE_2_STEP_LOGIN', False)

    # =====================================================================
    # STEP 1: LOGIN
    # =====================================================================
    if not use_2_step:
        print("\nSTEP 1: Login (Legacy Mode)...")
        login_payload = {
            "sw_token_b64": token_b64,
            "sw_pin": __config["SOFTWARETOKEN"]["PWD"],
            "schullung": is_schulung
        }

        login_res = send_request(login_payload, "/bex_akt_login")
        check_error(login_res, "Login")

        token = login_res.get("token")
        safe_id = login_res.get("safe-id")
        total_entries = login_res.get("total_entries")
        
    else:
        print("\nSTEP 1: Login (2-Step Mode)...")
        
        # --- Step 1.1: Fetch Challenge ---
        print(" -> Initiating login and fetching challenge (Step 1)...")
        step1_payload = {
            "schullung": is_schulung
        }
        step1_res = send_request(step1_payload, "/bex_akt_login_step1")
        check_error(step1_res, "Login Step 1")
        
        step1_token = step1_res.get("step1_token")
        challenge = step1_res.get("challenge")
        
        # --- Step 1.2: Local Client-Side Signature ---
        print(" -> Signing challenge locally using bex_api...")
        try:
            import bex_api as bex
        except ImportError:
            print("Error: 'bex_api' module is required for local signing in 2-step mode but was not found.")
            sys.exit(1)
            
        signature = bex.sign_cms_command_line_edition(
            {"token_b64": token_b64, "sw_pin": __config["SOFTWARETOKEN"]["PWD"]}, 
            challenge.encode("ascii")
        )
        if isinstance(signature, bytes):
            signature = signature.decode('utf-8')
            
        # --- Step 1.3: Complete Login ---
        print(" -> Submitting signed challenge to server (Step 2)...")
        step2_payload = {
            "step1_token": step1_token,
            "signed_challenge": signature
        }
        
        step2_res = send_request(step2_payload, "/bex_akt_login_step2")
        check_error(step2_res, "Login Step 2")
        
        token = step2_res.get("token")
        safe_id = step2_res.get("safe-id")
        total_entries = step2_res.get("total_entries")

    print(f"Login successful! Safe-ID: {safe_id}")
    print(f"Total_entries: {total_entries}")


    # =====================================================================
    # STEP 2: FETCH OVERVIEW (WITH PAGINATION)
    # =====================================================================
    print("\nSTEP 2: Fetching overview...")
    
    all_extracted_files = []
    current_page = 1
    total_pages = 1 # Will be updated after the first API call

    while current_page <= total_pages:
        print(f" -> Fetching page {current_page}...")
        overview_payload = {
            "token": token,
            "max_page_per_call": 20,
            "current_page": current_page 
        }
        
        overview_res = send_request(overview_payload, "/bex_akt_overview")
        check_error(overview_res, f"Overview fetch page {current_page}")
        
        # Token rotates on every call, we must catch the new one
        token = overview_res.get("token")
        
        # Accumulate files from current page
        page_files = overview_res.get("data", [])
        all_extracted_files.extend(page_files)
        
        total_pages = overview_res.get("total_pages", 1)
        current_page += 1

    print(f"\nOverview Fetched Successfully!")
    print(f" -> Total documents retrieved across all pages: {len(all_extracted_files)}")
    
    file_path = os.path.join(__current_path, "aktenuebersicht_komplett.json")
    with open(file_path, "w", encoding="utf-8") as json_file:
        json.dump(all_extracted_files, json_file, indent=4, ensure_ascii=False)

    print(f" -> Saved complete JSON overview to '{file_path}'")


    # =====================================================================
    # STEP 3: DOWNLOAD FIRST ZIP AND PDF DOCUMENT
    # =====================================================================
    if all_extracted_files and len(all_extracted_files) > 0:
        print(f"\nSTEP 3: Downloading documents (ZIP & PDF) for files...")
        
        for index, file_info in enumerate(all_extracted_files):
            aktenzeichen = file_info.get("aktenzeichen", f"Unbekannt_{index}")
            print(f"\n Processing [{index + 1}/{len(all_extracted_files)}] - Aktenzeichen: {aktenzeichen}")
            
            # 1. Download ZIP
            zip_url = file_info.get("zip_download_url")
            if zip_url:
                token = download_and_save_file(token, zip_url, ".zip", aktenzeichen)
            else:
                print("    -> No ZIP URL found. Skipping ZIP.")

            # 2. Download PDF
            pdf_url = file_info.get("pdf_download_url")
            if pdf_url:
                token = download_and_save_file(token, pdf_url, ".pdf", aktenzeichen)
            else:
                print("    -> No PDF URL found. Skipping PDF.")
                
            # Demo break
            print("\n    [DEMO MODE NOTICE]")
            print("    -> The loop is stopping here because this is only a demo script.")
            print("       It is not configured to perform automatic bulk downloads of all")
            print("       productive documents in order to prevent excess server load.")
            break
            
    else:
        print("\nSTEP 3: No files available in the overview. Skipping download.")


    # =====================================================================
    # STEP 4: LOGOUT
    # =====================================================================
    print("\nSTEP 4: Logout...")
    logout_payload = {
        "token": token
    }
    
    logout_res = send_request(logout_payload, "/bex_akt_logout")
    check_error(logout_res, "Logout")
    
    print(f"Logout successful: {logout_res.get('status')}")

if __name__ == "__main__":
    main()