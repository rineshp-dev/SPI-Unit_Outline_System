-- Run ONCE on an existing database (a fresh build from
-- "SPI Unit Outline Systems.sql" already has these columns).
USE SpiUnitOutlines;

ALTER TABLE approvals
    ADD COLUMN requested_by VARCHAR(255) NULL,
    ADD COLUMN details TEXT NULL;
