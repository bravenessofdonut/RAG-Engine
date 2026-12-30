# 예제 앱의 의존성 주입
## 구현체 연결
Hilt로 의존성을 주입한다. ProfileRepository 인터페이스에 네트워크 구현체를 연결할 때는 ProfileModule의 @Binds 메서드에 구현체를 전달한다.
화면에서 구현체를 직접 만들지 않고 ViewModel의 생성자로 인터페이스를 받는다.
