FROM python:3.12-slim

ARG TERRAFORM_VERSION=1.10.3

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl unzip ca-certificates \
    && curl -fsSL "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/terraform_${TERRAFORM_VERSION}_linux_amd64.zip" -o /tmp/terraform.zip \
    && unzip /tmp/terraform.zip -d /usr/local/bin \
    && rm /tmp/terraform.zip \
    && apt-get purge -y unzip && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# Pre-warm Google provider plugin cache so `terraform init` is instant at runtime
ENV TF_PLUGIN_CACHE_DIR=/opt/tf-plugin-cache
RUN mkdir -p /opt/tf-plugin-cache /tmp/tf-warm \
    && printf 'terraform {\n  required_providers {\n    google = {\n      source = "hashicorp/google"\n      version = "~> 6.0"\n    }\n  }\n}\n' > /tmp/tf-warm/main.tf \
    && terraform -chdir=/tmp/tf-warm init -backend=false \
    && rm -rf /tmp/tf-warm

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
