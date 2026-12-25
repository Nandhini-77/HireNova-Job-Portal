
import os
import requests
from dotenv import load_dotenv

# Load credentials from .env
load_dotenv()

APP_ID = os.getenv("ADZUNA_APP_ID")
APP_KEY = os.getenv("ADZUNA_APP_KEY")

# Check credentials
if not APP_ID or not APP_KEY:
    print("ERROR: Adzuna credentials are missing from .env")
    exit()

# Adzuna India job search API
url = "https://api.adzuna.com/v1/api/jobs/in/search/1"

params = {
    "app_id": APP_ID,
    "app_key": APP_KEY,
    "results_per_page": 5,
    "what": "Python Developer",
    "where": "India",
    "content-type": "application/json"
}

try:
    print("Connecting to Adzuna API...")

    response = requests.get(
        url,
        params=params,
        timeout=20
    )

    if response.status_code == 200:

        data = response.json()
        jobs = data.get("results", [])

        print("\nSUCCESS! Adzuna API connected.")
        print("Total matching jobs:", data.get("count", len(jobs)))

        if jobs:
            print("\nSample job listings:\n")

            for index, job in enumerate(jobs, start=1):
                company = job.get("company", {}).get(
                    "display_name", "Not specified"
                )

                location = job.get("location", {}).get(
                    "display_name", "Not specified"
                )

                print(f"Job {index}")
                print("Title:", job.get("title", "Not specified"))
                print("Company:", company)
                print("Location:", location)
                print("Apply:", job.get("redirect_url", "Not available"))
                print("-" * 40)

        else:
            print("API connected, but no matching jobs were returned.")

    else:
        print("API request failed.")
        print("Status code:", response.status_code)
        print("Error:", response.text[:500])

except requests.exceptions.RequestException as error:
    print("Connection error:", error)
