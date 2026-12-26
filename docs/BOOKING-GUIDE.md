# Find and book moving services

The main path is now **Move → Provider shortlist → Find providers → Contact and book**. You do not need to connect Gmail, copy a reply, upload a quote, or enter an email address to use it.

## What you can book

The provider search offers movers, cleaners, goods transport, packing help, storage, and furniture assembly or handyman services. You can also add any service manually using **Other**. Search starts near the move's current address; change the area when you need a service near the destination.

## What to do

1. Open a move and choose **Find and book providers**.
2. Select **Find providers**, choose the service type, and search. Cards show the business's phone and website if Google lists them. Google Places does not supply email addresses. Save a suitable business to your shortlist. If Google search is unavailable, choose **Add provider manually** and enter a name, phone number or website you already know. Both contact fields are optional for a physical shop.
3. On the shortlist, choose **Contact and book**. Open the business's Maps listing or website. For Google results, **Show current phone and website** loads contact details from the listing. Use the phone, website, booking page, or physical shop to check availability, scope, price, and any requirements. The business completes the actual booking; MoveWell does not submit an order to an external provider.
4. In MoveWell, set progress to **Contacted** while waiting or **Selected** when you have chosen the business but have not received confirmation. After the business accepts, set **Confirmed** and enter the agreed time or a confirmation reference. You can also record the agreed total price in your move's currency.

A confirmed provider with a saved time creates an appointment inside MoveWell. The end time is optional; when omitted, the appointment uses a one-hour calendar block. If you connect Google Calendar, it syncs that appointment to your primary calendar. See the [week 9 booking guide](PHASE-9-GUIDE.md) and [week 10 calendar guide](PHASE-10-GUIDE.md).

You can always edit or archive a provider. A provider marked **Confirmed** is a record of what you entered, not independent proof from the business. Check the business's own confirmation before paying or relying on a time.

The old quote-request and reply records remain in the database for anyone who already used them, but they are no longer required or linked in the normal booking flow. There is no Gmail connection or scheduled email check.

## Required setup

The existing Google Places search uses the project's `GOOGLE_PLACES_API_KEY`, which is already configured on this machine. It does not require each user to create an API key. Manual provider entry works without Google. A public deployment would use a server-owned Places key and the associated API quota.
