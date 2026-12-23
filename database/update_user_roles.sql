-- Run once on an existing database. 'course_coord' rows become 'unit_coord'.
ALTER TABLE account_access_requests
  MODIFY requested_role ENUM('admin','course_coord','academic_dean','unit_coord','basic') NOT NULL;
UPDATE account_access_requests SET requested_role='unit_coord' WHERE requested_role='course_coord';
ALTER TABLE account_access_requests
  MODIFY requested_role ENUM('admin','academic_dean','unit_coord','basic') NOT NULL;
