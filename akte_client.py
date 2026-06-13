"""
    beA.expert AKTENEINSICHT CLIENT / EXPERIMENTAL
    ---------------------------------
    Demo script not intented for production
    Version 1.0 / 12.06.2026
    (c) be next GmbH (Licence: GPL-2.0 & BSD-3-Clause)
    https://opensource.org/licenses/GPL-2.0
    https://opensource.org/licenses/BSD-3-Clause

    notice: to use this script you first need to
            subscribe to the beA.expert API 
            more info: https://bea.expert/api/

    1.0: initial version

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
            "SCHULUNG":False  # Change to True if you want to use the SPT environment
        },
    }

# =========================================================================
# API REQUEST WRAPPER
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


# =========================================================================
# MAIN 
# =========================================================================
def main():
    print("Starting Akteneinsicht Client ...")

    if __config["SOFTWARETOKEN"]["B64"]=="":
        if not os.path.exists(__config["SOFTWARETOKEN"]["FILE"]):
            print(f"File not found: {__config["SOFTWARETOKEN"]["FILE"]}")
            sys.exit(1)
            
        with open(__config["SOFTWARETOKEN"]["FILE"], "rb") as f:
            token_b64 = base64.b64encode(f.read()).decode('ascii')
    else:
        token_b64=__config["SOFTWARETOKEN"]["B64"]

    if token_b64=="":
        print(f"Error: Token is empty!")
        sys.exit(1)


    # =====================================================================
    # STEP 1: LOGIN
    # =====================================================================
    print("\nSTEP 1: Login...")
    login_payload = {
        "sw_token_b64": token_b64,
        "sw_pin": __config["SOFTWARETOKEN"]["PWD"],
        "schullung": __config.getboolean('SOFTWARETOKEN', 'SCHULUNG')
    }

    login_res = send_request(login_payload, "/bex_akt_login")
    check_error(login_res, "Login")

    token = login_res.get("token")
    safe_id = login_res.get("safe-id")
    total_entries = login_res.get("total_entries")
    print(f"Login successful! Safe-ID: {safe_id}")
    print(f"Total_entries: {total_entries}")


    # =====================================================================
    # STEP 2: FETCH OVERVIEW
    # =====================================================================
    print("\nSTEP 2: Fetching overview...")
    
    overview_payload = {
        "token": token,
        "max_page_per_call": 20,  # Valid values: 5, 10, 20, 30, 50, 75
        "current_page": 1         # The specific page you want to fetch
    }
    
    overview_res = send_request(overview_payload, "/bex_akt_overview")
    check_error(overview_res, "Overview fetch")
    
    token = overview_res.get("token")
    server_msg = overview_res.get("message", "")
    extracted_files = overview_res.get("data", [])
    
    curr_page = overview_res.get("current_page", 1)
    total_pages = overview_res.get("total_pages", 1)
    total_entries = overview_res.get("total_entries", 0)
    
    print(f"Overview Fetched Successfully!")
    print(f" -> Server response: {server_msg}")
    print(f" -> Page {curr_page} of {total_pages} (Total files: {total_entries})")
    
    file_path = os.path.join(__current_path, f"zip_downloads_page_{curr_page}.json")
    with open(file_path, "w", encoding="utf-8") as json_file:
        json.dump(extracted_files, json_file, indent=4, ensure_ascii=False)

    print(f" -> Saved JSON content to '{file_path}'")


    # =====================================================================
    # STEP 3: DOWNLOAD FIRST ZIP DOCUMENT (IF AVAILABLE)
    # =====================================================================
    if extracted_files and len(extracted_files) > 0:
        print("\nSTEP 3: Downloading the first ZIP document...")
        
        # Grab the first file from the JSON array --> FOR TEST PURPOSES
        first_file = extracted_files[0]
        file_url = first_file.get("zip_download_url")
                
        if file_url:
            download_payload = {
                "token": token,
                "url": file_url
            }
            
            download_res = send_request(download_payload, "/bex_akt_download_file")
            check_error(download_res, "File download")

            token = download_res.get("token")
            b64_zip_payload = download_res.get("payload")
            
            if b64_zip_payload:

                url_path = urllib.parse.urlparse(file_url).path
                raw_basename = urllib.parse.unquote(os.path.basename(url_path))
                
                # Strip strictly invalid OS filename characters, but preserve valid UTF-8 (ä, ö, ü, ß, etc.)
                invalid_chars = '<>:"/\\|?*'
                clean_basename = ''.join(c for c in raw_basename if c not in invalid_chars)
                
                if not clean_basename or clean_basename == "aktenuebersicht":
                    safe_aktenzeichen = first_file.get("aktenzeichen", "Unbekannt").replace("/", "_").replace(" ", "_")
                    zip_filename = f"Akte_{safe_aktenzeichen}.zip" # Naming fallback
                else:
                    # Ensure the filename ends with .zip
                    zip_filename = clean_basename if clean_basename.lower().endswith('.zip') else f"{clean_basename}.zip"

                zip_data = base64.b64decode(b64_zip_payload)
                zip_filepath = os.path.join(__current_path, zip_filename)
                
                with open(zip_filepath, "wb") as zip_file:
                    zip_file.write(zip_data)
                    
                print(f"Successfully downloaded and saved '{zip_filename}' ({len(zip_data)} bytes)")
            else:
                print("Server returned success but payload was empty.")
        else:
            print("First file entry does not contain a valid ZIP URL. Skipping download.")
            
    else:
        print("\nSTEP 3: No files available in the overview to download. Skipping download.")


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