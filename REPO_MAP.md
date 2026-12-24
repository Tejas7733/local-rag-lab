# REPO_MAP (auto-generated, signatures only)
Regenerate: python scripts/repo_map.py
Read this + named files only. Do not explore.

## apps\api\app\api\health.py
class HealthResponse(BaseModel)  # L11
class DetailedHealthResponse(HealthResponse)  # L19
async def health_check() -> HealthResponse  # L27
async def detailed_health_check() -> DetailedHealthResponse  # L44
async def readiness_check() -> HealthResponse  # L87
## apps\api\app\core\config.py
class Settings(BaseSettings)  # L7
## apps\api\app\db\models.py
class IngestionStage(str, Enum)  # L9
class IngestionStatus(str, Enum)  # L21
class Document()  # L30
class ParentChunk()  # L42
class Chunk()  # L55
class IngestionJob()  # L71
## apps\api\app\db\session.py
class Database()  # L11
  def __init__(self, dsn: str) -> None  # L14
  async def connect(self) -> None  # L18
  async def disconnect(self) -> None  # L32
  async def connection(self) -> AsyncGenerator[AsyncConnection, None]  # L39
  async def transaction(self) -> AsyncGenerator[AsyncConnection, None]  # L47
## apps\api\app\main.py
async def lifespan(app: FastAPI)  # L14
def create_app() -> FastAPI  # L23
## apps\api\app\services\ingest_scanner.py
class ScanResult()  # L24
class IngestScanner()  # L35
  def __init__(self, corpus_path: str) -> None  # L38
  async def compute_sha256(self, file_path: Path) -> str  # L41
  async def get_file_info(self, file_path: Path) -> tuple[int, datetime]  # L51
  async def upsert_document(self, scan_result: ScanResult) -> tuple[Document, bool]  # L56
  async def create_ingestion_job(self, files_total: int) -> IngestionJob  # L87
  async def update_ingestion_job(self, job_id: UUID, stage: Optional[IngestionStage], status: Optional[IngestionStatus], error_message: Optional[str], files_processed: Optional[int], files_deduped: Optional[int], chunks_created: Optional[int], completed_at: Optional[datetime]) -> IngestionJob  # L121
  async def get_ingestion_job(self, job_id: UUID) -> IngestionJob  # L153
  async def scan_files(self) -> AsyncGenerator[Path, None]  # L177
  async def count_files(self) -> int  # L183
  async def process_file(self, file_path: Path, job_id: UUID) -> ScanResult  # L190
  async def run_ingestion(self) -> IngestionJob  # L223
## apps\api\tests\conftest.py
async def clean_db_tables()  # L16
def pytest_configure(config)  # L25
def event_loop_policy()  # L34
## apps\api\tests\test_dedupe.py
def temp_corpus()  # L13
def scanner(temp_corpus)  # L34
async def test_compute_sha256(scanner)  # L40
async def test_upsert_document_new(scanner)  # L50
async def test_upsert_document_dedupe(scanner)  # L76
async def test_full_ingestion_deduplication(scanner)  # L104
async def test_ingestion_job_tracking(scanner)  # L140
async def test_ingestion_job_failure(scanner)  # L180
def _datetime_now(self)  # L197
## apps\api\tests\test_health.py
async def test_health_check() -> None  # L9
async def test_readiness_check_without_db() -> None  # L22
async def test_detailed_health_check_without_db() -> None  # L38
## scripts\repo_map.py
def sig(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str  # L17
def map_file(path: Path, root: Path) -> list[str]  # L33
def main() -> int  # L51
