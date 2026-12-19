FROM python:3.11-slim
WORKDIR /workcell
ENV PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libegl1 libglib2.0-0 libdbus-1-3 libfontconfig1 libxkbcommon0 fonts-dejavu-core ffmpeg && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY robocell robocell
COPY tests tests
RUN python -m unittest discover -s tests -v
ENTRYPOINT ["python", "-m", "robocell"]
CMD ["benchmark", "--out", "/results"]
