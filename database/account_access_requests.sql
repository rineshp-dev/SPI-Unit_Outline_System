-- SPI staff account access request workflow
-- Run this once against the MySQL database used by the Flask application.
CREATE TABLE IF NOT EXISTS account_access_requests (
    request_id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(255) NOT NULL,
    staff_id VARCHAR(80) NOT NULL,
    requested_role ENUM('admin','academic_dean','unit_coord','basic') NOT NULL,
    reason VARCHAR(1000) NOT NULL,
    status ENUM('Pending','Approved','Rejected') NOT NULL DEFAULT 'Pending',
    review_note VARCHAR(1000) NULL,
    reviewed_by VARCHAR(255) NULL,
    reviewed_at DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_account_request_status_created (status, created_at),
    INDEX idx_account_request_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
