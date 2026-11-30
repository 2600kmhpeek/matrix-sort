CREATE TABLE alembic_version (
	version_num VARCHAR(32) NOT NULL, 
	CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
CREATE TABLE tags (
	id INTEGER NOT NULL, 
	name VARCHAR(40) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (name)
);
CREATE TABLE users (
	id INTEGER NOT NULL, 
	username VARCHAR(50) NOT NULL, 
	display_name VARCHAR(100) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_users_username ON users (username);
CREATE TABLE matrices (
	id INTEGER NOT NULL, 
	owner_id INTEGER NOT NULL, 
	title VARCHAR(120) NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(owner_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE INDEX ix_matrices_owner_id ON matrices (owner_id);
CREATE TABLE user_settings (
	user_id INTEGER NOT NULL, 
	sort_order VARCHAR(4) NOT NULL, 
	page_size INTEGER NOT NULL, 
	theme VARCHAR(10) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);
CREATE TABLE matrix_elements (
	matrix_id INTEGER NOT NULL, 
	row_idx INTEGER NOT NULL, 
	col_idx INTEGER NOT NULL, 
	value FLOAT NOT NULL, 
	PRIMARY KEY (matrix_id, row_idx, col_idx), 
	FOREIGN KEY(matrix_id) REFERENCES matrices (id) ON DELETE CASCADE
);
CREATE TABLE matrix_tags (
	matrix_id INTEGER NOT NULL, 
	tag_id INTEGER NOT NULL, 
	PRIMARY KEY (matrix_id, tag_id), 
	FOREIGN KEY(matrix_id) REFERENCES matrices (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES tags (id) ON DELETE CASCADE
);
CREATE TABLE sort_runs (
	id INTEGER NOT NULL, 
	matrix_id INTEGER NOT NULL, 
	"order" VARCHAR(4) NOT NULL, 
	duration_ms FLOAT NOT NULL, 
	created_at DATETIME NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(matrix_id) REFERENCES matrices (id) ON DELETE CASCADE
);
CREATE INDEX ix_sort_runs_matrix_id ON sort_runs (matrix_id);
CREATE TABLE result_elements (
	run_id INTEGER NOT NULL, 
	position INTEGER NOT NULL, 
	value FLOAT NOT NULL, 
	PRIMARY KEY (run_id, position), 
	FOREIGN KEY(run_id) REFERENCES sort_runs (id) ON DELETE CASCADE
);
