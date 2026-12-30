# 예제 앱의 계층별 책임
화면은 사용자의 동작을 ViewModel에 전달하고 상태를 그린다.
비즈니스 규칙과 저장소 인터페이스는 domain 모듈에 둔다.
서버 호출과 DTO 변환은 data 모듈에서 담당한다. domain은 Android SDK에 의존하지 않는다.
