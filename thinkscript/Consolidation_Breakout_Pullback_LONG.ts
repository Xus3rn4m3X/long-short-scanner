# Consolidation Breakout Pullback Scanner — LONG (Top Sketch)
# Pattern: Tight sideways consolidation -> breakout upward -> pullback into circle zone
# Paste into: thinkorswim -> Scan -> Stock Hacker -> Add filter -> Study -> Custom -> thinkScript Editor

input consolidationBars = 12;      # Length of the sideways base/chop
input atrLength = 14;              # ATR period for volatility scaling
input maxRangeATR = 3.5;           # Max base height in ATRs (lower = tighter range)
input maxDriftRatio = 0.60;        # Max |end-start| drift vs base height (lower = flatter)
input minBreakoutATR = 1.5;        # Min breakout distance above base in ATRs
input maxSetupBars = 25;           # Max bars since breakout bar (capped at 40)
input minRetracePct = 35.0;        # Start of circle zone (% retrace of breakout leg)
input maxRetracePct = 80.0;        # End of circle zone (% retrace of breakout leg)
input retestToleranceATR = 0.25;   # Allowed dip back into the old box top (in ATRs)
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

def longBreakStart = isTightBox and close > boxHigh and close[1] <= boxHigh[1];

# Hard cap at 40 so GetValue max_offset stays a valid thinkScript constant
def effMaxSetup = Min(maxSetupBars, 40);

def longBO = fold i = 1 to 41 with lo = 0
    while i <= effMaxSetup and lo == 0
    do if !IsNaN(GetValue(longBreakStart, i, 40)) and GetValue(longBreakStart, i, 40) == 1
       then i else 0;

def hasLongBO = longBO > 0;
def longBoxHigh = if hasLongBO then GetValue(boxHigh, longBO, 40) else Double.NaN;
def longBreakAtr = if hasLongBO then GetValue(avgAtr, longBO, 40) else Double.NaN;

def longPeak = fold j = 1 to 41 with lp = 0
    while hasLongBO and j <= longBO
    do Max(lp, GetValue(high, j, 40));

def longMinClose = fold k = 1 to 41 with lm = close
    while hasLongBO and k <= longBO
    do Min(lm, GetValue(close, k, 40));

def longTol = retestToleranceATR * longBreakAtr;
def longMove = longPeak - longBoxHigh;
def longRetrace = if hasLongBO and longMove > 0 then (longPeak - close) / longMove else 0;

def longInZone =
    hasLongBO
    and longBreakAtr > 0
    and longMove >= minBreakoutATR * longBreakAtr
    and longMinClose >= longBoxHigh - longTol
    and high <= longPeak
    and longRetrace >= minRetracePct / 100.0
    and longRetrace <= maxRetracePct / 100.0
    and close >= longBoxHigh - longTol;

def longPrevInZone = if IsNaN(longInZone[1]) then 0 else longInZone[1];

plot LongScan = if triggerOnEntryOnly then (longInZone and !longPrevInZone) else longInZone;
