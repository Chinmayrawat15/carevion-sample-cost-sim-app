CREATE SCHEMA sample_app_v2
    AUTHORIZATION carevion;

CREATE TABLE sample_app_v2.user_detail (
  user_id  varchar(20)  primary key , 
  password_hash VARCHAR(100) null ,
  org_id  VARCHAR(50) not null ,
  permissions VARCHAR(30)  null ,
  first_name VARCHAR(30) null ,
  last_name VARCHAR(30)  null ,
  location VARCHAR(30)  null ,
  updated_time  timestamp default now()
);
