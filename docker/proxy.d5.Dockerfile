FROM nginx:1.28.3-alpine
COPY infra/nginx.d5.conf /etc/nginx/nginx.conf.template
COPY infra/proxy-d5-entrypoint.sh /proxy-entrypoint.sh
USER nginx
EXPOSE 8080
ENTRYPOINT ["sh", "/proxy-entrypoint.sh"]
