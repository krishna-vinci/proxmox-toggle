FROM python:3.12-slim

WORKDIR /app

COPY proxmox_toggle.py /app/proxmox_toggle.py

EXPOSE 8787

CMD ["python3", "/app/proxmox_toggle.py"]
