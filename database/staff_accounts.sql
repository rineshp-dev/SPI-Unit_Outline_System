-- Email and password sign-in. Run once against the existing database.
-- Add accounts with: python create_account.py
CREATE TABLE IF NOT EXISTS staff_accounts (
    email VARCHAR(255) NOT NULL PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    role ENUM('admin','course_coord','unit_coord') NOT NULL,
    password_hash VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
