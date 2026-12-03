BEGIN TRANSACTION;
CREATE TABLE call_attempts (
	id INTEGER NOT NULL, 
	occurrence_id INTEGER NOT NULL, 
	attempt_no INTEGER NOT NULL, 
	channel VARCHAR(10) NOT NULL, 
	started_at DATETIME NOT NULL, 
	ended_at DATETIME, 
	outcome VARCHAR(10), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_attempt_number_per_occurrence UNIQUE (occurrence_id, attempt_no), 
	CONSTRAINT ck_attempts_number_positive CHECK (attempt_no >= 1), 
	CONSTRAINT ck_attempts_channel CHECK (channel IN ('simulator', 'telephone')), 
	CONSTRAINT ck_attempts_outcome CHECK (outcome IN ('answered', 'no_answer', 'failed')), 
	FOREIGN KEY(occurrence_id) REFERENCES reminder_occurrences (id)
);
INSERT INTO "call_attempts" VALUES(1,1,1,'simulator','2026-12-02 05:27:30.127446','2026-12-02 05:27:30.127446','answered');
INSERT INTO "call_attempts" VALUES(2,2,1,'simulator','2026-12-02 05:27:30.162735','2026-12-02 05:27:30.162735','no_answer');
INSERT INTO "call_attempts" VALUES(3,2,2,'simulator','2026-12-02 05:27:30.165482','2026-12-02 05:27:30.165482','no_answer');
INSERT INTO "call_attempts" VALUES(4,3,1,'simulator','2026-12-02 05:27:30.172468','2026-12-02 05:27:30.172468','answered');
CREATE TABLE elder_reports (
	id INTEGER NOT NULL, 
	occurrence_id INTEGER NOT NULL, 
	call_attempt_id INTEGER, 
	report_type VARCHAR(20) NOT NULL, 
	heard_text TEXT NOT NULL, 
	matched_rule VARCHAR(100), 
	source VARCHAR(25) NOT NULL, 
	corrects_report_id INTEGER, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_reports_type CHECK (report_type IN ('REPORTED_TAKEN', 'REPORTED_NOT_TAKEN', 'NEEDS_CLARIFICATION', 'HELP_REQUESTED', 'UNCLEAR')), 
	CONSTRAINT ck_reports_source CHECK (source IN ('simulator_voice', 'simulator_text', 'caregiver_correction')), 
	FOREIGN KEY(occurrence_id) REFERENCES reminder_occurrences (id), 
	FOREIGN KEY(call_attempt_id) REFERENCES call_attempts (id), 
	FOREIGN KEY(corrects_report_id) REFERENCES elder_reports (id)
);
INSERT INTO "elder_reports" VALUES(1,1,1,'REPORTED_TAKEN','Haan, le li','R8_taken','simulator_text',NULL,'2026-12-02 05:27:30.158305');
INSERT INTO "elder_reports" VALUES(2,3,4,'HELP_REQUESTED','madad chahiye','R1_help','simulator_text',NULL,'2026-12-02 05:27:30.175557');
CREATE TABLE elders (
	id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	address_as VARCHAR(50) NOT NULL, 
	phone VARCHAR(20) NOT NULL, 
	language VARCHAR(2) NOT NULL, 
	caregiver_name VARCHAR(100) NOT NULL, 
	consent_given BOOLEAN NOT NULL, 
	consent_recorded_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_elders_language CHECK (language IN ('hi', 'mr'))
);
INSERT INTO "elders" VALUES(1,'Kamla Devi (demo)','दादी जी','+91 90000 00001','hi','Rohan (demo caregiver)',1,'2026-12-02 05:27:30.097457','2026-12-02 05:27:30.109074');
CREATE TABLE medicines (
	id INTEGER NOT NULL, 
	elder_id INTEGER NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	spoken_name VARCHAR(100) NOT NULL, 
	instruction_text TEXT, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(elder_id) REFERENCES elders (id)
);
INSERT INTO "medicines" VALUES(1,1,'BP medicine','BP wali dawa',NULL,'2026-12-02 05:27:30.110165');
INSERT INTO "medicines" VALUES(2,1,'Sugar medicine','sugar wali dawa',NULL,'2026-12-02 05:27:30.110707');
INSERT INTO "medicines" VALUES(3,1,'Calcium tablet','calcium ki goli',NULL,'2026-12-02 05:27:30.111768');
CREATE TABLE notifications (
	id INTEGER NOT NULL, 
	elder_id INTEGER NOT NULL, 
	occurrence_id INTEGER, 
	kind VARCHAR(20) NOT NULL, 
	message TEXT NOT NULL, 
	channel VARCHAR(10) NOT NULL, 
	delivery_status VARCHAR(10) NOT NULL, 
	delivered_at DATETIME, 
	dedupe_key VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_notifications_kind CHECK (kind IN ('HELP_REQUESTED', 'NO_RESPONSE')), 
	CONSTRAINT ck_notifications_channel CHECK (channel IN ('dashboard', 'telegram')), 
	CONSTRAINT ck_notifications_delivery CHECK (delivery_status IN ('pending', 'delivered', 'failed')), 
	FOREIGN KEY(elder_id) REFERENCES elders (id), 
	FOREIGN KEY(occurrence_id) REFERENCES reminder_occurrences (id), 
	UNIQUE (dedupe_key)
);
INSERT INTO "notifications" VALUES(1,1,2,'NO_RESPONSE','Kamla Devi (demo) did not answer both call attempts for Sugar medicine (14:00 IST). Nothing was reported. This is a dashboard note only.','dashboard','pending',NULL,'no_response:occurrence:2','2026-12-02 05:27:30.169645');
INSERT INTO "notifications" VALUES(2,1,3,'HELP_REQUESTED','Kamla Devi (demo) asked for help during the Calcium tablet reminder (20:00 IST). Heard: "madad chahiye". This is a dashboard note only; nobody has been contacted. If it is an emergency, call 112.','dashboard','pending',NULL,'help_requested:occurrence:3','2026-12-02 05:27:30.176569');
CREATE TABLE reminder_occurrences (
	id INTEGER NOT NULL, 
	schedule_item_id INTEGER NOT NULL, 
	due_date DATE NOT NULL, 
	due_time VARCHAR(5) NOT NULL, 
	status VARCHAR(20) NOT NULL, 
	status_updated_at DATETIME NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_occurrence_schedule_and_date UNIQUE (schedule_item_id, due_date), 
	CONSTRAINT ck_occurrences_status CHECK (status IN ('scheduled', 'reported_taken', 'reported_not_taken', 'unclear', 'no_response', 'help_requested')), 
	FOREIGN KEY(schedule_item_id) REFERENCES schedule_items (id)
);
INSERT INTO "reminder_occurrences" VALUES(1,1,'2026-12-02','08:00','reported_taken','2026-12-02 05:27:30.158305','2026-12-02 05:27:30.113448');
INSERT INTO "reminder_occurrences" VALUES(2,2,'2026-12-02','14:00','no_response','2026-12-02 05:27:30.165482','2026-12-02 05:27:30.113448');
INSERT INTO "reminder_occurrences" VALUES(3,3,'2026-12-02','20:00','help_requested','2026-12-02 05:27:30.175557','2026-12-02 05:27:30.113448');
CREATE TABLE schedule_items (
	id INTEGER NOT NULL, 
	medicine_id INTEGER NOT NULL, 
	time_of_day VARCHAR(5) NOT NULL, 
	repeat_days VARCHAR(13) NOT NULL, 
	active BOOLEAN NOT NULL, 
	verified BOOLEAN NOT NULL, 
	verified_by VARCHAR(100), 
	verified_at DATETIME, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT ck_schedule_items_time_format CHECK (time_of_day GLOB '[01][0-9]:[0-5][0-9]' OR time_of_day GLOB '2[0-3]:[0-5][0-9]'), 
	CONSTRAINT ck_schedule_items_verified_has_who_and_when CHECK (verified = 0 OR (verified_by IS NOT NULL AND verified_at IS NOT NULL)), 
	FOREIGN KEY(medicine_id) REFERENCES medicines (id)
);
INSERT INTO "schedule_items" VALUES(1,1,'08:00','0,1,2,3,4,5,6',1,1,'Rohan (demo caregiver)','2026-12-02 05:27:30.097457','2026-12-02 05:27:30.111271');
INSERT INTO "schedule_items" VALUES(2,2,'14:00','0,1,2,3,4,5,6',1,1,'Rohan (demo caregiver)','2026-12-02 05:27:30.097457','2026-12-02 05:27:30.111901');
INSERT INTO "schedule_items" VALUES(3,3,'20:00','0,1,2,3,4,5,6',1,1,'Rohan (demo caregiver)','2026-12-02 05:27:30.097457','2026-12-02 05:27:30.112108');
CREATE TRIGGER elder_reports_no_update BEFORE UPDATE ON elder_reports BEGIN SELECT RAISE(ABORT, 'elder_reports is append-only: add a correction row instead'); END;
CREATE TRIGGER elder_reports_no_delete BEFORE DELETE ON elder_reports BEGIN SELECT RAISE(ABORT, 'elder_reports is append-only: rows cannot be deleted'); END;
COMMIT;
