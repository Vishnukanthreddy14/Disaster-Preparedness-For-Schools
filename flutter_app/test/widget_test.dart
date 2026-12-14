import 'package:flutter_test/flutter_test.dart';
import 'package:school_evac_flutter/main.dart';

void main() {
  testWidgets('SchoolEvacApp renders minimal evacuation screen and navigates to field survey',
      (WidgetTester tester) async {
    await tester.pumpWidget(const SchoolEvacApp(autoConnect: false));
    expect(find.text('SchoolEvac'), findsOneWidget);
    expect(find.text('HOST'), findsOneWidget);

    await tester.tap(find.byTooltip('GNSS Field Survey'));
    await tester.pumpAndSettle();
    expect(find.text('FIELD GNSS SURVEY WALK (iOS & ANDROID)'), findsOneWidget);
  });
}
