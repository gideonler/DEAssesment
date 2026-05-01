FROM postgres:16

ENV POSTGRES_DB=ecommerce_sales
ENV POSTGRES_USER=ecommerce_user
ENV POSTGRES_PASSWORD=p@ssword123

COPY section-2/sql/ddl-tables/ecommerce_sales_schema.sql /docker-entrypoint-initdb.d/01_schema.sql
COPY section-1/output/successful/ /docker-entrypoint-initdb.d/section-1-successful/
COPY section-2/sql/seed_data.sh /docker-entrypoint-initdb.d/02_seed_data.sh
