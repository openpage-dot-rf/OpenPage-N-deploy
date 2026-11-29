# Развёртывание Kubernetes

## Установка пакетов

Выполняется на всех нодах после [подготовки containerd](../containerd/README.md), которая включает настройку лимитов inotify.

sudo apt install -y curl gpg
sudo mkdir -p /etc/apt/keyrings

curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.34/deb/Release.key \
  | sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg

sudo cp kubernetes.list /etc/apt/sources.list.d/kubernetes.list
sudo apt update

sudo apt install -y kubeadm=1.34.13-1.1 kubelet=1.34.13-1.1 kubectl=1.34.13-1.1

sudo apt-mark hold kubelet kubeadm kubectl
sudo systemctl enable kubelet

Swap должен быть отключён, в том числе после перезагрузки.

## Инициализация control plane

cat init.yml cluster.yml kubelet.yml > /tmp/kubeadm-init.yml

Между конфигурациями необходимо добавить разделители YAML `---`.
Можно сразу собрать файл следующим образом:

{ cat init.yml; printf '\n---\n'; cat cluster.yml; printf '\n---\n'; cat kubelet.yml; } > /tmp/kubeadm-init.yml

sudo kubeadm init --config /tmp/kubeadm-init.yml

## Настройка kubectl

mkdir -p ~/.kube
sudo cp /etc/kubernetes/admin.conf ~/.kube/config
sudo chown "$(id -u):$(id -g)" ~/.kube/config
chmod 600 ~/.kube/config

## Подключение worker

На control plane:

sudo kubeadm token create --print-join-command

Полученную команду выполнить на worker с sudo.

## Проверка

kubectl get nodes -o wide

До установки Cilium ноды могут находиться в состоянии NotReady.