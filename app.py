import os
import time
import logging
from flask import Flask, send_file, jsonify, request
from flask_cors import CORS
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import threading
import json
from dotenv import load_dotenv
from logging.handlers import RotatingFileHandler

app = Flask(__name__)
CORS(app)

# Setup logging
log_formatter = logging.Formatter('%(asctime)s %(levelname)s: %(message)s [in %(pathname)s:%(lineno)d]')
log_file = 'app.log'
file_handler = RotatingFileHandler(log_file, maxBytes=10240, backupCount=10)
file_handler.setFormatter(log_formatter)
file_handler.setLevel(logging.INFO)

# Add the file handler to the logger
app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)

progress_status = {"progress": 0}
wait_me = False
lock = threading.Lock()

load_dotenv()  # Add this near the top of your file, after imports

def wait_for_file(file_path, progress_status, start_progress, end_progress, timeout=60):
    """Wait for a file to appear at `file_path` within `timeout` seconds."""
    start_time = time.time()
    progress_range = end_progress - start_progress
    while True:
        # Check if the file exists
        if os.path.exists(file_path):
            app.logger.info(f"File {file_path} has been created.")
            progress_status["progress"] = end_progress
            break
        # Check if the timeout has been exceeded
        elif time.time() - start_time > timeout:
            app.logger.warning(f"Timeout: File {file_path} was not found within {timeout} seconds.")
            progress_status["progress"] = end_progress
            break
        # Update progress
        elapsed = time.time() - start_time
        progress = start_progress + (elapsed / timeout) * progress_range
        progress_status["progress"] = min(int(progress), end_progress - 1)
        # Wait for 1 second before checking again
        time.sleep(1)

def delete_file_if_exists(file_path):
    if os.path.exists(file_path):
        deleted = False
        while not deleted:
            try:
                if os.path.exists(file_path):
                    os.remove(file_path)
                    deleted = True
                else:
                    deleted = True
            except OSError:
                time.sleep(1)
                pass

def setup_chrome_driver():
    chrome_options = webdriver.ChromeOptions()

    appState = {
        'recentDestinations': [
        {
            'id': 'Save as PDF',
            'origin': 'local',
            'account': ''
        }   ],
        'selectedDestinationId': 'Save as PDF',
        'version': 2
        }
    prefs = {
        'printing.print_preview_sticky_settings.appState': json.dumps(appState),
        'savefile.default_directory': os.getcwd()
        }
    chrome_options.add_experimental_option('prefs', prefs)
    chrome_options.add_argument('ignore-certificate-errors')
    chrome_options.add_argument('--log-level=1')
    chrome_options.add_argument('--kiosk-printing')

    return webdriver.Chrome(options=chrome_options)

def generate_pdf(url, element_id, pdf_path):
    global progress_status, wait_me
    progress_status["progress"] = 0
    wait_me = True

    try:
        delete_file_if_exists(pdf_path)
        progress_status["progress"] = 10

        driver = setup_chrome_driver()
        progress_status["progress"] = 20

        with driver:
            wait = WebDriverWait(driver, 60)
            driver.get(url)
            progress_status["progress"] = 25

            element = wait.until(EC.visibility_of_element_located((By.ID, element_id)))
            progress_status["progress"] = 40

            driver.execute_script('window.print();')
            progress_status["progress"] = 60

            wait_for_file(pdf_path, progress_status, 60, 90)

    except Exception as e:
        app.logger.error(f"An error occurred: {e}")
        raise
    finally:
        progress_status["progress"] = 100
        wait_me = False

    if os.path.exists(pdf_path):
        return send_file(pdf_path, as_attachment=True, download_name='generated_report.pdf', mimetype='application/pdf')
    else:
        return send_file(os.path.join(os.getcwd(), 'blank.pdf'), as_attachment=True, download_name='generated_report.pdf', mimetype='application/pdf')

@app.route('/quotation_test')
def quotation_test():
    with lock:
        id = request.args.get('id')
        url = f'{os.getenv("FELIIX_TEST_URL")}/quotation_test?id={id}'
        pdf_path = os.path.join(os.getcwd(), "Quotation Form.pdf")
        return generate_pdf(url, 'qn_page', pdf_path)

@app.route('/quotation_pageless_test')
def quotation_pageless_test():
    with lock:
        id = request.args.get('id')
        url = f'{os.getenv("FELIIX_TEST_URL")}/quotation_pageless_test?id={id}'
        pdf_path = os.path.join(os.getcwd(), "Quotation Form.pdf")
        return generate_pdf(url, 'my_page', pdf_path)

@app.route('/quotation')
def quotation():
    with lock:
        id = request.args.get('id')
        url = f'{os.getenv("FELIIX_URL")}/quotation_test?id={id}'
        pdf_path = os.path.join(os.getcwd(), "Quotation Form.pdf")
        return generate_pdf(url, 'qn_page', pdf_path)

@app.route('/quotation_pageless')
def quotation_pageless():
    with lock:
        id = request.args.get('id')
        url = f'{os.getenv("FELIIX_URL")}/quotation_pageless_test?id={id}'
        pdf_path = os.path.join(os.getcwd(), "Quotation Form.pdf")
        return generate_pdf(url, 'my_page', pdf_path)

@app.route('/progress', methods=['GET'])
def get_progress():
    global progress_status
    return jsonify(progress_status)  # Send current progress

@app.route('/is_progress', methods=['GET'])
def is_progress():
    global wait_me
    json_s = {
        "progress" : wait_me
    }
    return jsonify(json_s)  # Send current progress

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5001)
