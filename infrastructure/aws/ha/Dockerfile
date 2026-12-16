FROM postgres:16-alpine
RUN apk add --no-cache python3 py3-pip py3-psutil py3-requests py3-yaml py3-dateutil py3-urllib3 py3-packaging py3-six py3-prettytable \
 && apk add --no-cache --virtual .build gcc musl-dev python3-dev \
 && python3 -m venv --system-site-packages /opt/patroni \
 && /opt/patroni/bin/pip install --no-cache-dir 'patroni[etcd3]==4.1.6' 'psycopg2>=2.9.10,<3' \
 && apk del .build
ENV PATH=/opt/patroni/bin:$PATH
USER postgres
ENTRYPOINT ["patroni"]
CMD ["/etc/cloudbox/patroni.yml"]
