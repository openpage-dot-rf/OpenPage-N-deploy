# Подготовка container runtime
Выполняется на всех нодах Kubernetes под Debian 13.
Используемая версия containerd — 1.7.24.

## Установка

sudo apt update
sudo apt install -y containerd

## Настройка модулей ядра

sudo cp k8s.conf /etc/modules-load.d/k8s.conf
sudo modprobe overlay
sudo modprobe br_netfilter

## Настройка сетевых параметров ядра

sudo cp 99-kubernetes.conf /etc/sysctl.d/99-kubernetes.conf
sudo sysctl --system


## Настройка containerd

sudo mkdir -p /etc/containerd
sudo cp config.toml /etc/containerd/config.toml
sudo systemctl enable containerd
sudo systemctl restart containerd


## Проверка

systemctl is-active containerd
containerd --version
