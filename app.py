import os
from flask import Flask, render_template_string

app = Flask(__name__)

@app.route('/')
def home():
    return "<h1>ASVERA Muhasebe Sistemi</h1><p>Merhaba knka! Sistem calisiyor.</p>"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=10000)
