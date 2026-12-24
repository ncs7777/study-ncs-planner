FROM nginx:alpine
COPY gateway/nginx.k8s.conf /etc/nginx/conf.d/default.conf
COPY frontend /usr/share/nginx/html
EXPOSE 80
