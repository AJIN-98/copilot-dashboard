#!/usr/bin/env python3
"""Serve the dashboard locally so it can load data.json automatically."""
import http.server, socketserver, webbrowser, os
os.chdir(os.path.dirname(os.path.abspath(__file__)))
PORT = 8000
with socketserver.TCPServer(("127.0.0.1", PORT), http.server.SimpleHTTPRequestHandler) as httpd:
    url = "http://127.0.0.1:%d/" % PORT
    print("Dashboard at", url, "(Ctrl+C to stop)")
    webbrowser.open(url)
    httpd.serve_forever()
