# Подготовка Longhorn

## Системные зависимости

Выполняется на всех нодах Kubernetes.

sudo apt update
sudo apt install -y open-iscsi nfs-common
sudo systemctl enable --now iscsid

## Подготовка нод хранения

Longhorn использует диски только на специально
помеченных нодах.

kubectl label node k8s-worker-01 node.longhorn.io/create-default-disk=true --overwrite

Директория хранения данных: /var/lib/longhorn.

Control plane для хранения данных не используется.

## Установка

argocd app sync longhorn

## Проверка

kubectl -n longhorn-system get pods
kubectl -n longhorn-system get nodes.longhorn.io
kubectl get storageclass

StorageClass longhorn должен быть установлен в качестве класса хранения по умолчанию.
