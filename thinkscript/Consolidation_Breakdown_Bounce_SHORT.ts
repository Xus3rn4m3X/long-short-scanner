# Consolidation Breakdown Bounce Scanner — SHORT (Bottom Sketch)
# Pattern: Tight sideways consolidation -> breakdown downward -> bounce into circle zone
# Paste into: thinkorswim -> Scan -> Stock Hacker -> Add filter -> Study -> Custom -> thinkScript Editor

input consolidationBars = 12;      # Length of the sideways base/chop
input atrLength = 14;              # ATR period for volatility scaling
input maxRangeATR = 3.5;           # Max base height in ATRs (lower = tighter range)
input maxDriftRatio = 0.60;        # Max |end-start| drift vs base height (lower = flatter)
input minBreakoutATR = 1.5;        # Min breakdown distance below base in ATRs
input maxSetupBars = 25;           # Max bars since breakdown bar (capped at 40)
input minRetracePct = 35.0;        # Start of circle zone (% retrace of breakdown leg)
input maxRetracePct = 80.0;        # End of circle zone (% retrace of breakdown leg)
input retestToleranceATR = 0.25;   # Allowed poke back into the old box bottom (in ATRs)
input triggerOnEntryOnly = yes;    # Yes = fire once entering circle; No = stay on while in zone

def avgAtr = ATR(atrLength);
def boxHigh = Highest(high[1], consolidationBars);
def boxLow = Lowest(low[1], consolidationBars);
def boxHeight = boxHigh - boxLow;
def boxDrift = AbsValue(close[1] - close[consolidationBars]);

def isTightBox =
    !IsNaN(avgAtr)
    and avgAtr > 0
    and boxHeight > 0
    and boxHeight <= maxRangeATR * avgAtr
    and boxDrift <= maxDriftRatio * boxHeight;

def shortBreakStart = isTightBox and close < boxLow and close[1] >= boxLow[1];

# Hard cap at 40 so GetValue max_offset stays a valid thinkScript constant
def effMaxSetup = Min(maxSetupBars, 40);

def shortBO = fold m = 1 to 41 with so = 0
    while m <= effMaxSetup and so == 0
    do if !IsNaN(GetValue(shortBreakStart, m, 40)) and GetValue(shortBreakStart, m, 40) == 1
       then m else 0;

def hasShortBO = shortBO > 0;
def shortBoxLow = if hasShortBO then GetValue(boxLow, shortBO, 40) else Double.NaN;
def shortBreakAtr = if hasShortBO then GetValue(avgAtr, shortBO, 40) else Double.NaN;

def shortTrough = fold n = 1 to 41 with st = high
    while hasShortBO and n <= shortBO
    do Min(st, GetValue(low, n, 40));

def shortMaxClose = fold q = 1 to 41 with sm = close
    while hasShortBO and q <= shortBO
    do Max(sm, GetValue(close, q, 40));

def shortTol = retestToleranceATR * shortBreakAtr;
def shortMove = shortBoxLow - shortTrough;
def shortRetrace = if hasShortBO and shortMove > 0 then (close - shortTrough) / shortMove else 0;

def shortInZone =
    hasShortBO
    and shortBreakAtr > 0
    and shortMove >= minBreakoutATR * shortBreakAtr
    and shortMaxClose <= shortBoxLow + shortTol
    and low >= shortTrough
    and shortRetrace >= minRetracePct / 100.0
    and shortRetrace <= maxRetracePct / 100.0
    and close <= shortBoxLow + shortTol;

def shortPrevInZone = if IsNaN(shortInZone[1]) then 0 else shortInZone[1];

plot ShortScan = if triggerOnEntryOnly then (shortInZone and !shortPrevInZone) else shortInZone;
