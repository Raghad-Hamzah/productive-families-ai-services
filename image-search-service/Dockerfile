FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV TORCH_HOME=/root/.cache/torch

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

RUN python -c "from torchvision.models import EfficientNet_B0_Weights; EfficientNet_B0_Weights.DEFAULT.get_state_dict(progress=True)"

COPY . .

EXPOSE 5000

CMD ["python", "app.py"]
