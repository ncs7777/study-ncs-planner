\getenv auth_password AUTH_DB_PASSWORD
\getenv plan_password PLAN_DB_PASSWORD
\getenv social_password SOCIAL_DB_PASSWORD

CREATE ROLE auth_user   LOGIN PASSWORD :'auth_password';
CREATE ROLE plan_user   LOGIN PASSWORD :'plan_password';
CREATE ROLE social_user LOGIN PASSWORD :'social_password';

CREATE SCHEMA auth   AUTHORIZATION auth_user;
CREATE SCHEMA plan   AUTHORIZATION plan_user;
CREATE SCHEMA social AUTHORIZATION social_user;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
